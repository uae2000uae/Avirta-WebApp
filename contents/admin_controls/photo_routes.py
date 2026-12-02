"""Flask routes for the Photo Cards admin page: generate with AI, review, save and delete.

Registered from app.py via ``register_photo_card_routes(app, ...)``. Admin only.

    /photo_cards                               the page (generator, review, library)
    /api/photo_cards/generate        POST      start a generation job
    /api/photo_cards/jobs/<job_id>             job progress and the cards to review
    /api/photo_cards/preview/<job_id>/<n>      the photo of card n of a finished job
    /api/photo_cards/save            POST      save the chosen cards of a job
    /api/photo_cards/delete/<card_id> POST     delete one saved card
"""
from __future__ import annotations

import io
from functools import wraps

from flask import abort, flash, jsonify, redirect, render_template, request, send_file, session, url_for

from questionmanagement.ai_engine import photo_generator, service
from questionmanagement.ai_engine.client import AIError
from questionmanagement.photo_cards import IMAGE_TYPES, category_id_of, get_store

JOB_KIND = "photo_cards"


def register_photo_card_routes(app, *, admin_setup, request_sync=None, store=None):
    """Register the Photo Cards admin routes.

    Args:
        app (Flask): The Flask application instance.
        admin_setup: AdminSetup instance (AI settings, logs, stats).
        request_sync (callable): request_sync(reason) queues a GitHub sync of app data (PRJ-016).
        store: The photo card store (default: the app's shared one).
    """
    store = store or get_store()

    def is_admin() -> bool:
        return bool(session.get("admin_authenticated", False))

    def admin_api(fn):
        @wraps(fn)
        def wrapper(*a, **k):
            if not is_admin():
                return jsonify({"ok": False, "error": "Not authenticated"}), 401
            return fn(*a, **k)
        return wrapper

    def sync(reason: str) -> None:
        if request_sync:
            try:
                request_sync(reason)
            except Exception:
                pass  # saving never fails because of GitHub

    def public_card(index: int, card: dict, job_id: str) -> dict:
        """A generated card without its photo bytes, for the review list."""
        shown = {k: v for k, v in card.items() if k not in ("image", "extension")}
        shown["index"] = index
        shown["preview"] = url_for("photo_cards_preview", job_id=job_id, index=index)
        return shown

    @app.route("/photo_cards", methods=["GET"], endpoint="photo_cards_admin")
    def photo_cards_admin():
        if not is_admin():
            flash("You must be logged in as an admin to access this page.", "error")
            return redirect(url_for("admin_controls"))
        store.load_questions()
        cards = sorted(store.questions.values(), key=lambda c: (c.get("category_id", ""), c["id"]))
        try:
            _, runtime = service.build_client(admin_setup)
            ai_summary, ai_error = f"{runtime['label']} · {runtime['model']}", ""
        except AIError as exc:
            ai_summary, ai_error = "", str(exc)
        return render_template("photo_cards.html", categories=store.categories(), cards=cards,
                               ai_summary=ai_summary, ai_error=ai_error, max_cards=photo_generator.MAX_CARDS)

    @app.route("/api/photo_cards/generate", methods=["POST"], endpoint="photo_cards_generate")
    @admin_api
    def photo_cards_generate():
        data = request.get_json(silent=True) or {}
        category = (data.get("category") or "").strip()[:60]
        if not category:
            return jsonify({"ok": False, "error": "Enter a category."}), 400
        running = service.jobs.latest(JOB_KIND)
        if running and running["status"] == "running":
            return jsonify({"ok": False, "error": "A generation is already running.", "job_id": running["id"]}), 409
        try:
            client, runtime = service.build_client(admin_setup)
        except AIError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        subjects = [s.strip()[:120] for s in str(data.get("subjects") or "").replace(",", "\n").splitlines() if s.strip()]
        req = {
            "category": category,
            "subjects": subjects[:photo_generator.MAX_CARDS * 2],
            "count": data.get("count") or 6,
            "language": data.get("language") or "english",
            "difficulty": data.get("difficulty") or "mixed",
        }
        store.load_questions()
        category_id = category_id_of(category)
        existing = [c.get("subject", "") for c in store.questions.values() if c.get("category_id") == category_id]
        job_id = service.jobs.create(JOB_KIND, model=runtime["model"], option=runtime["label"])
        service.run_in_background(job_id, photo_generator.generate, client, runtime, req, existing)
        admin_setup.log_event(f"AI photo cards started: '{category}' ({runtime['model']})", category="AI")
        return jsonify({"ok": True, "job_id": job_id})

    @app.route("/api/photo_cards/jobs/<job_id>", methods=["GET"], endpoint="photo_cards_job")
    @admin_api
    def photo_cards_job(job_id):
        job = service.jobs.get(job_id)
        if not job or job.get("kind") != JOB_KIND:
            return jsonify({"ok": False, "error": "Job not found (the service may have restarted)."}), 404
        shown = {k: v for k, v in job.items() if k != "cards"}
        shown["cards"] = [public_card(i, card, job_id) for i, card in enumerate(job.get("cards") or [])]
        return jsonify({"ok": True, "job": shown})

    @app.route("/api/photo_cards/preview/<job_id>/<int:index>", methods=["GET"], endpoint="photo_cards_preview")
    def photo_cards_preview(job_id, index):
        if not is_admin():
            abort(401)
        job = service.jobs.get(job_id) or {}
        cards = job.get("cards") or []
        if job.get("kind") != JOB_KIND or not 0 <= index < len(cards):
            abort(404)
        return send_file(io.BytesIO(cards[index]["image"]), mimetype=IMAGE_TYPES[cards[index]["extension"]])

    @app.route("/api/photo_cards/save", methods=["POST"], endpoint="photo_cards_save")
    @admin_api
    def photo_cards_save():
        data = request.get_json(silent=True) or {}
        job = service.jobs.get(str(data.get("job_id") or "")) or {}
        cards = job.get("cards") or []
        if job.get("kind") != JOB_KIND or not cards:
            return jsonify({"ok": False, "error": "These cards are no longer available. Generate them again."}), 404
        category = (data.get("category") or job.get("category") or "").strip()
        saved_before = set(job.get("saved") or [])
        saved = []
        for index in data.get("indexes") or []:
            if not isinstance(index, int) or not 0 <= index < len(cards) or index in saved_before:
                continue
            card = cards[index]
            if store.add_card(category, card, card["image"], card["extension"]):
                saved.append(index)
        if saved:
            service.jobs.update(job["id"], saved=sorted(saved_before | set(saved)))
            admin_setup.record_stat("ai_generations")
            admin_setup.log_event(f"Saved {len(saved)} AI photo card(s) to '{category}'", level="SUCCESS", category="AI")
            sync(f"photo cards added ({category})")
        return jsonify({"ok": True, "saved": saved, "total": len(store.questions)})

    @app.route("/api/photo_cards/delete/<card_id>", methods=["POST"], endpoint="photo_cards_delete")
    @admin_api
    def photo_cards_delete(card_id):
        if not store.delete_card(card_id):
            return jsonify({"ok": False, "error": "Card not found."}), 404
        admin_setup.log_event(f"Deleted photo card {card_id}", category="CONTENT")
        sync(f"photo card deleted ({card_id})")
        return jsonify({"ok": True})

    return app
