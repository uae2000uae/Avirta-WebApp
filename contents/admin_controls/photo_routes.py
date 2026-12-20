"""Flask routes for the Photo Cards admin page: generate with AI, review, save and delete.

Registered from app.py via ``register_photo_card_routes(app, ...)``. Admin only.

    /photo_cards                               the page: overview, then tabs Categories, Questions, AI Generator
    /photo_cards/category/<category_id> GET/POST  edit a category: names, AI prompt, tags, help tools
    /api/photo_cards/generate        POST      start a generation job (an existing category or a new name)
    /api/photo_cards/jobs/<job_id>             job progress and the cards to review
    /api/photo_cards/preview/<job_id>/<n>      the photo of card n of a finished job
    /api/photo_cards/save            POST      save the chosen cards of a job
    /api/photo_cards/delete/<card_id> POST     delete one saved card
    /photo_cards/edit/<card_id>      GET/POST  edit one saved card: texts, Arabic, credit, focus, photo
"""
from __future__ import annotations

import io
from functools import wraps

from flask import abort, flash, jsonify, redirect, render_template, request, send_file, session, url_for

from questionmanagement.ai_engine import photo_generator, service
from questionmanagement.ai_engine.client import AIError
from questionmanagement.photo_cards import (IMAGE_TYPES, MAX_AI_PROMPT, POINT_VALUES, category_id_of, clean_focus,
                                            get_store, language_code, starts_zoomed_out)

CATEGORIES_TAB = "photo-panel-categories"      # the Categories tab's id: /photo_cards#photo-panel-categories

JOB_KIND = "photo_cards"
MAX_UPLOAD = 15 * 1024 * 1024


def other_language(card: dict) -> str:
    """The key of a card's translation block: "ar" for English cards, "en" for Arabic ones."""
    return "en" if language_code(card.get("language")) == "ar" else "ar"


def _lines(value) -> list:
    return [line.strip() for line in str(value or "").replace(",", "\n").splitlines() if line.strip()]


def _question(form, prefix: str, qtype: str) -> dict:
    """One question (main or bonus) in the card's own language, from the edit form."""
    options = [form.get(f"{prefix}opt{i}", "").strip() for i in range(1, 5)]
    if qtype == "multiple_choice":
        try:
            answer = options[int(form.get(f"{prefix}correct_index", ""))]
        except (ValueError, IndexError):
            answer = ""
    elif qtype == "true_false":
        answer = form.get(f"{prefix}tf_answer", "")
    else:
        answer = form.get(f"{prefix}text_answer", "").strip()
    return {"type": qtype, "question": form.get(f"{prefix}question", "").strip(),
            "options": options if qtype == "multiple_choice" else [], "correct_answer": answer,
            "acceptable_answers": _lines(form.get(f"{prefix}acceptable")),
            "explanation": form.get(f"{prefix}explanation", "").strip()}


def _translated(form, prefix: str, original: dict) -> dict:
    """The same question in the other language. The right option and True/False come from the original."""
    translated = _question(form, prefix, original["type"])
    if original["type"] == "multiple_choice":
        try:
            index = original["options"].index(original["correct_answer"])
            translated["correct_answer"] = translated["options"][index]
        except (ValueError, IndexError):
            translated["correct_answer"] = ""
    elif original["type"] == "true_false":
        translated["correct_answer"] = original["correct_answer"]
    return translated


def edit_changes(form, card: dict) -> dict:
    """The changes the edit page sends, in the shape ``PhotoCardStore.update_card`` takes."""
    main = _question(form, "", form.get("type") or card.get("type"))
    changes = dict(main, category=form.get("category", "").strip(), subject=form.get("subject", "").strip(),
                   points=form.get("points"), active=bool(form.get("active")), hint=form.get("hint", "").strip())
    bonus = _question(form, "b_", form.get("b_type") or "true_false") if form.get("has_bonus") else None
    changes["bonus"] = bonus
    other = other_language(card)
    if form.get("tr_question", "").strip():
        block = _translated(form, "tr_", main)
        block["hint"] = form.get("tr_hint", "").strip()
        if bonus:
            block["bonus"] = _translated(form, "tr_b_", bonus)
        changes[other] = block
    else:
        changes[other] = None
    focus = [form.get("focus_x"), form.get("focus_y")]
    changes["photo"] = {key: form.get(key, "") for key in ("author", "license", "license_url", "source_url")}
    changes["photo"]["focus"] = focus
    return changes


def category_changes(form) -> dict:
    """The changes the category edit page sends, in the shape ``save_category_settings`` takes."""
    zoom_out = bool(form.get("zoom_out"))
    return {"en": form.get("en", "").strip(), "ar": form.get("ar", "").strip(),
            "ai_prompt": form.get("ai_prompt", "").strip(), "tags": form.getlist("tags"),
            "zoom_out": zoom_out, "hint": bool(form.get("hint")),
            # The starting view only matters with Zoom Out off; with it on, photos start zoomed in.
            "start": "out" if (not zoom_out and form.get("start") == "out") else "in"}


def category_rows(store, use_counts: dict, per_game: int) -> list:
    """One row per category that has cards, for the Categories tab: its settings and counts."""
    rows = {}
    for card in store.questions.values():
        cid = card.get("category_id", "")
        row = rows.setdefault(cid, {"id": cid, "cards": 0, "playable": 0, "fresh": 0, "plays": 0})
        row["cards"] += 1
        uses = int(use_counts.get(card["id"], 0) or 0)
        row["plays"] += uses
        row["fresh"] += 1 if uses == 0 else 0
        row["playable"] += 1 if card.get("active", True) and store.image_path(card["id"]) else 0
    for row in rows.values():
        row.update(store.category_settings(row["id"]))
        row["low"] = row["fresh"] < per_game
    return sorted(rows.values(), key=lambda r: r["en"].casefold())


def preview_card(card: dict, changes: dict) -> dict:
    """The card as typed on a refused save, so the form shows the admin's text again."""
    shown = dict(card)
    shown.update({k: v for k, v in changes.items() if k not in ("photo", "category")})
    shown["photo"] = dict(card.get("photo") or {}, **{k: v for k, v in changes["photo"].items() if k != "focus"})
    shown["photo"]["focus"] = clean_focus(changes["photo"]["focus"])
    if changes.get("category"):
        shown["category_id"] = category_id_of(changes["category"])
    return shown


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
        names = {cid: store.category_name(cid) for cid in {c.get("category_id", "") for c in cards}}
        from contents.accounts import session as account_session, usage as account_usage
        from contents.photowall.photowall import OPTIONS as GAME_OPTIONS
        from questionmanagement import category_tags as ctags
        from questionmanagement.bank_stats import bank_dashboard
        from questionmanagement.photo_cards import has_language
        use_counts = account_usage.counts(account_session.current_account_id())
        per_game = next(o["default"] for o in GAME_OPTIONS if o["name"] == "tiles")
        tag_map = store.category_tag_map()
        # Only the topics some photo category has: the rest belong to the question bank and would show 0.
        used_tags = {tid for cid in names for tid in tag_map.get(cid, [])}
        tag_defs = {t["id"]: t for t in ctags.all_tags() if t["id"] in used_tags}
        dash = bank_dashboard(cards, {cid: {"name": name} for cid, name in names.items()}, tag_map, tag_defs,
                              per_game=per_game, use_counts=use_counts, unit="photo cards")
        dash["kpis"]["bilingual"] = sum(1 for c in cards if has_language(c, "en") and has_language(c, "ar"))
        dash["kpis"]["unplayable"] = sum(1 for c in cards if not (c.get("active", True) and store.image_path(c["id"])))
        return render_template("photo_cards.html", cards=cards,
                               use_counts=use_counts, dash=dash,
                               category_rows=category_rows(store, use_counts, per_game),
                               tag_defs=tag_defs,
                               category_names=dict(sorted(names.items(), key=lambda item: item[1])),
                               point_values=POINT_VALUES, ai_summary=ai_summary, ai_error=ai_error,
                               max_cards=photo_generator.MAX_CARDS, default_cards=photo_generator.DEFAULT_CARDS)

    @app.route("/photo_cards/category/<category_id>", methods=["GET", "POST"], endpoint="photo_cards_category_edit")
    def photo_cards_category_edit(category_id):
        if not is_admin():
            flash("You must be logged in as an admin to access this page.", "error")
            return redirect(url_for("admin_controls"))
        store.load_questions()
        count = sum(1 for c in store.questions.values() if c.get("category_id") == category_id)
        if not count:
            flash(f"The photo category {category_id} has no cards.", "error")
            return redirect(url_for("photo_cards_admin") + "#" + CATEGORIES_TAB)
        settings = store.category_settings(category_id)
        error = None
        if request.method == "POST":
            changes = category_changes(request.form)
            error = store.save_category_settings(category_id, changes)
            if not error:
                admin_setup.log_event(f"Edited photo category {category_id}", category="CONTENT")
                sync(f"photo category edited ({category_id})")
                flash(f"Saved {changes['en']}.", "success")
                return redirect(url_for("photo_cards_admin") + "#" + CATEGORIES_TAB)
            settings.update(changes)            # keep what was typed
        from questionmanagement import category_tags as ctags
        return render_template("photo_category_edit.html", category_id=category_id, settings=settings,
                               card_count=count, error=error, tag_groups=ctags.tags_by_group(groups=("topic",)), max_ai_prompt=MAX_AI_PROMPT,
                               back_url=url_for("photo_cards_admin") + "#" + CATEGORIES_TAB)

    @app.route("/api/photo_cards/generate", methods=["POST"], endpoint="photo_cards_generate")
    @admin_api
    def photo_cards_generate():
        data = request.get_json(silent=True) or {}
        category = (data.get("category") or "").strip()[:60]
        if not category:
            return jsonify({"ok": False, "error": "Pick a category, or type a name for a new one."}), 400
        running = service.jobs.latest(JOB_KIND)
        if running and running["status"] == "running":
            return jsonify({"ok": False, "error": "A generation is already running.", "job_id": running["id"]}), 409
        try:
            client, runtime = service.build_client(admin_setup)
        except AIError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        subjects, instructions = photo_generator.read_requests(str(data.get("subjects") or ""))
        store.load_questions()
        category_id = store.category_id_for(category)
        req = {
            "category": category,
            "subjects": subjects[:photo_generator.MAX_CARDS * 2],
            "instructions": instructions,
            "count": data.get("count") or photo_generator.DEFAULT_CARDS,
            "points": photo_generator.points_choice(data.get("points")) or "mixed",
            # An existing category's own guidance for the AI (set on its Categories tab card).
            "ai_prompt": store.category_settings(category_id)["ai_prompt"],
        }
        existing = [c.get("subject", "") for c in store.questions.values() if c.get("category_id") == category_id]
        # The job keeps where its cards go: the category as typed, and a new category's Arabic name.
        job_id = service.jobs.create(JOB_KIND, model=runtime["model"], option=runtime["label"], category=category,
                                     category_ar=str(data.get("category_ar") or "").strip()[:60])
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
        category = (job.get("category") or data.get("category") or "").strip()   # where the job was made for
        saved_before = set(job.get("saved") or [])
        saved = []
        for index in data.get("indexes") or []:
            if not isinstance(index, int) or not 0 <= index < len(cards) or index in saved_before:
                continue
            card = cards[index]
            if store.add_card(category, card, card["image"], card["extension"]):
                saved.append(index)
        if saved:
            store.name_new_category(store.category_id_for(category), category, job.get("category_ar") or "")
            service.jobs.update(job["id"], saved=sorted(saved_before | set(saved)))
            admin_setup.record_stat("ai_generations")
            admin_setup.log_event(f"Saved {len(saved)} AI photo card(s) to '{category}'", level="SUCCESS", category="AI")
            sync(f"photo cards added ({category})")
        return jsonify({"ok": True, "saved": saved, "total": len(store.questions)})

    @app.route("/photo_cards/edit/<card_id>", methods=["GET", "POST"], endpoint="photo_cards_edit")
    def photo_cards_edit(card_id):
        if not is_admin():
            flash("You must be logged in as an admin to access this page.", "error")
            return redirect(url_for("admin_controls"))
        card = store.get_card(card_id)
        if not card:
            flash(f"Photo card {card_id} was not found.", "error")
            return redirect(url_for("photo_cards_admin"))
        error = None
        form_card = card
        if request.method == "POST":
            changes = edit_changes(request.form, card)
            upload = request.files.get("new_photo")
            image = upload.read() if upload and upload.filename else None
            if image is not None and len(image) > MAX_UPLOAD:
                error = "The new photo is larger than 15 MB."
            else:
                error = store.update_card(card_id, changes, image)
            if not error:
                admin_setup.log_event(f"Edited photo card {card_id}", category="CONTENT")
                sync(f"photo card edited ({card_id})")
                flash(f"Saved {card_id}.", "success")
                return redirect(url_for("photo_cards_edit", card_id=card_id))
            form_card = preview_card(card, changes)     # keep what was typed
        tr_key = other_language(card)
        # Categories that start zoomed out show the whole photo: the zoom frame is off for them.
        # Their names (both languages) let the page follow the Category field as it is typed.
        full_view_names = sorted({name.casefold() for s in store.all_category_settings().values()
                                  if starts_zoomed_out(s) for name in (s['en'], s['ar']) if name})
        return render_template("photo_card_edit.html", card=form_card, card_id=card_id, error=error,
                               full_view_names=full_view_names,
                               full_view=starts_zoomed_out(store.category_settings(card["category_id"])),
                               tr_key=tr_key, tr=form_card.get(tr_key) or {},
                               own_label="Arabic" if tr_key == "en" else "English",
                               tr_label="English" if tr_key == "en" else "Arabic",
                               categories=store.categories(), point_values=POINT_VALUES,
                               category_name=store.category_name(card["category_id"]),
                               photo_url=url_for("photowall_photo", card_id=card_id,
                                                 v=(card.get("photo") or {}).get("file", "")))

    @app.route("/api/photo_cards/delete/<card_id>", methods=["POST"], endpoint="photo_cards_delete")
    @admin_api
    def photo_cards_delete(card_id):
        if not store.delete_card(card_id):
            return jsonify({"ok": False, "error": "Card not found."}), 404
        admin_setup.log_event(f"Deleted photo card {card_id}", category="CONTENT")
        sync(f"photo card deleted ({card_id})")
        return jsonify({"ok": True})

    return app
