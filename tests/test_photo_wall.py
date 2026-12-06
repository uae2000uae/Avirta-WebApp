"""Photo Wall: the photo card store, the game in both answer modes, the photo
sources and the AI photo-card generator (Wikipedia and the AI are mocked)."""
import pytest

from contents.game_room import room_store
from contents.photowall import photowall_game_room as game
from contents.photowall.photowall_game_room import PhotoWallRoom
from questionmanagement import photo_sources
from questionmanagement.ai_engine import photo_generator, service
from questionmanagement.photo_cards import PhotoCardStore, category_id_of, clean_question

JPEG = b"\xff\xd8\xff\xe0 not really a photo"


def card(subject, points=100, bonus=True, qtype="multiple_choice"):
    data = {"subject": subject, "points": points, "type": qtype, "question": f"What is this ({subject})?",
            "options": [subject, "B", "C", "D"] if qtype == "multiple_choice" else [],
            "correct_answer": subject, "explanation": f"It is {subject}.", "hint": "A clue.",
            "photo": {"width": 960, "height": 640, "author": "A. Author", "license": "CC BY 4.0",
                      "source_url": "https://commons.wikimedia.org/wiki/File:X.jpg"}}
    if bonus:
        data["bonus"] = {"type": "true_false", "question": "It is real.", "correct_answer": "True", "points": 100}
    return data


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setattr("questionmanagement.usage_ledger.get_totals", lambda: {})
    monkeypatch.setattr(game, "record_use", lambda card_id: None)
    s = PhotoCardStore(str(tmp_path / "photo_cards"))
    for i, points in enumerate([100, 200, 300, 400, 500, 100]):
        assert s.add_card("Test Sights", card(f"Sight {i}", points), JPEG, ".jpg")
    return s


def new_room(store, **settings):
    room = PhotoWallRoom("photowall_t1", "Test", "Ali", ["test_sights"],
                         question_types=["multiple_choice", "true_false", "text"], tiles=3, **settings)
    room.add_player("Sara")
    assert room.create_board(store)[1]
    return room


def first_tile(room):
    return next(t["id"] for group in room.get_state(True, "Ali")["wall"] for t in group["tiles"] if not t["done"])


# ---------------------------------------------------------------- the store
def test_store_saves_cards_with_ids_photos_and_categories(store):
    assert sorted(store.questions) == [f"P{i:07d}" for i in range(1, 7)]
    assert store.categories() == {"test_sights": {"name": "Test Sights", "count": 6}}
    assert store.image_path("P0000001").endswith(".jpg") and "P0000001_" in store.image_path("P0000001")
    reloaded = PhotoCardStore(store.root)
    assert reloaded.get_card("P0000003")["subject"] == "Sight 2"
    assert len(reloaded.get_questions_by_category("test_sights")) == 6


def test_store_refuses_bad_cards_and_bad_photos(store):
    assert store.add_card("x", card("Bad"), JPEG, ".svg") is None                  # not a photo type
    assert store.add_card("x", dict(card("Bad"), correct_answer="Not an option"), JPEG, ".jpg") is None
    assert clean_question({"type": "true_false", "question": "Q", "correct_answer": "Yes"}) is None
    assert category_id_of("World  Landmarks!") == "world_landmarks!"
    assert store.delete_card("P0000006") and "P0000006" not in store.questions
    assert store.next_id() == "P0000007"       # a deleted card's id is never given out again
    assert PhotoCardStore(store.root).next_id() == "P0000007"


def test_a_card_without_its_photo_is_not_playable(store):
    import os
    os.remove(store.image_path("P0000002"))
    assert "P0000002" not in [c["id"] for c in store.get_questions_by_category("test_sights")]
    assert store.categories()["test_sights"]["count"] == 5


# ---------------------------------------------------------------- host mode
def test_wall_is_coded_by_column_and_level_and_hides_the_subject(store):
    room = new_room(store)
    state = room.get_state(True, "Ali")
    tiles = state["wall"][0]["tiles"]
    # Column letter, then 1 for the easiest; the wall lists the hardest first.
    assert [t["number"] for t in tiles] == ["A3", "A2", "A1"]
    if len(state["wall"]) > 1:
        assert state["wall"][1]["tiles"][-1]["number"] == "B1"
    assert [t["points"] for t in tiles] == sorted((t["points"] for t in tiles), reverse=True)
    assert "subject" not in str(state) and state["can_pick"] and state["actions"] == []
    assert room.get_state(False, "Sara")["can_pick"] is False       # host mode: only the host picks


def test_zoom_and_hint_lower_what_the_question_is_worth(store):
    room = new_room(store)
    assert room.perform("pick", first_tile(room))
    points = room.card["points"]
    state = room.get_state(True, "Ali")
    assert state["photo"]["scale"] == 3.0 and "credit" not in state["photo"] and state["hint"] is None
    assert [a["id"] for a in state["actions"]] == ["zoom_out", "hint", "reveal_answer"]
    assert room.perform("zoom_out") and room.current_value() == int(points * 0.75)
    assert room.perform("zoom_out") and room.get_state(True, "Ali")["photo"]["scale"] == 1.0
    assert not room.perform("zoom_out")                              # already the whole photo
    assert room.perform("hint") and room.get_state(False, "Sara")["hint"] == "A clue."
    assert room.current_value() == int(points * 0.25)                # never below a quarter
    assert room.perform("choose", room.current_question["correct_answer"])
    assert room.scores["Ali"] == int(points * 0.25)
    assert room.get_state(False, "Sara")["photo"]["credit"]["license"] == "CC BY 4.0"


def test_the_timer_waits_for_the_photo_and_the_gauge_shows_the_current_worth(store):
    room = new_room(store)
    room.perform("pick", first_tile(room))
    room.question_started_at -= 20                                   # a slow photo: 20 seconds pass
    state = room.get_state(True, "Ali")
    assert state["timer_waiting"] and state["time_left"] == room.time_limit
    assert room.perform("photo_ready") and not room.perform("photo_ready")
    state = room.get_state(True, "Ali")
    assert not state["timer_waiting"] and state["time_left"] == room.time_limit
    assert state["progress"] == "1 / 3" and all(chip["label"] != "Worth" for chip in state["chips"])
    points = room.card["points"]
    room.perform("zoom_out")
    assert room.get_state(True, "Ali")["question"]["points"] == int(points * 0.75)
    assert not room.allows("Sara", "photo_ready")                    # only the host's screen starts the clock


def test_bonus_follows_a_correct_answer_only(store):
    room = new_room(store)
    room.perform("pick", first_tile(room))
    room.perform("choose", "B")                                      # wrong
    assert [a["id"] for a in room.get_state(True, "Ali")["actions"]] == ["next"]
    room.perform("next")
    assert room.current_player == "Sara"
    room.perform("pick", first_tile(room))
    worth = room.current_value()
    room.perform("choose", room.current_question["correct_answer"])
    assert [a["id"] for a in room.get_state(True, "Ali")["actions"]] == ["bonus", "next"]
    assert room.perform("bonus") and room.stage == "bonus" and room.current_value() == 100
    assert [a["id"] for a in room.get_state(True, "Ali")["actions"]] == ["reveal_answer"]   # no zoom or hint
    room.perform("choose", "True")
    assert room.scores["Sara"] == worth + 100
    assert [a["id"] for a in room.get_state(True, "Ali")["actions"]] == ["next"]


def test_bonus_can_be_switched_off_and_the_game_ends_with_a_winner(store):
    room = new_room(store, bonus="off")
    for _ in range(3):
        room.perform("pick", first_tile(room))
        room.perform("choose", room.current_question["correct_answer"])
        assert "bonus" not in [a["id"] for a in room.get_state(True, "Ali")["actions"]]
        room.perform("next")
    assert room.phase == "over" and room.winners() == ["Ali"]


def test_same_cards_can_be_reused_and_random_ignores_play_counts(store):
    first = new_room(store)
    again = PhotoWallRoom("photowall_t2", "Test", "Ali", ["ignored"], tiles=3, cards="same",
                          reuse_cards=first.play_again_args()["reuse_cards"])
    assert again.create_board(store)[1] and set(again.tile_numbers) == set(first.tile_numbers)
    for card_id in list(store.questions)[:3]:
        store.questions[card_id]["use_count"] = 50
    picked = set()
    for _ in range(12):
        picked |= set(new_room(store, cards="random").tile_numbers)
    assert picked & set(list(store.questions)[:3])                   # played cards still come up


# ---------------------------------------------------------------- phones mode
def test_phones_mode_everyone_answers_and_everyone_right_scores(store):
    room = new_room(store, answering="phones")
    assert room.allows("Ali", "pick") and not room.allows("Sara", "pick")      # Ali's turn to pick
    assert room.perform("pick", first_tile(room), actor="Ali")
    assert room.get_state(False, "Sara")["answer_action"] == "answer"
    assert not room.perform("choose", "B") and not room.perform("correct")     # the host does not judge
    worth = room.current_value()
    answer = room.current_question["correct_answer"]
    assert room.perform("answer", answer, actor="Sara")
    sara = room.get_state(False, "Sara")
    assert sara["my_answer"] == answer and sara["answer_action"] is None and "answer" not in sara["question"]
    assert not room.perform("answer", "B", actor="Sara")                       # one answer each
    assert room.phase == "question"
    assert room.perform("answer", "B", actor="Ali")                            # the last answer closes it
    assert room.phase == "answer" and room.scores == {"Ali": 0, "Sara": worth}
    assert room.get_state(False, "Sara")["result"] is True and room.get_state(True, "Ali")["result"] is False
    assert [a["id"] for a in room.get_state(True, "Ali")["actions"]] == ["bonus", "next"]


def test_phones_mode_reveal_counts_missing_answers_as_wrong_and_checks_typed_answers(store):
    assert store.add_card("Test Sights", card("Burj Khalifa", 100, bonus=False, qtype="text"), JPEG, ".jpg")
    room = PhotoWallRoom("photowall_t3", "Test", "Ali", ["test_sights"], question_types=["text"],
                         tiles=1, answering="phones")
    room.add_player("Sara")
    room.create_board(store)
    room.perform("pick", first_tile(room), actor="Ali")
    assert room.get_state(False, "Sara")["question"]["typed"] is True
    assert room.perform("answer", "  burj khalifa ", actor="Sara")
    assert room.perform("reveal_answer")                                       # Ali never answered
    assert room.scores == {"Ali": 0, "Sara": 100}


def test_room_survives_the_room_store_round_trip(store):
    room = new_room(store, answering="phones")
    room.perform("pick", first_tile(room), actor="Ali")
    restored = room_store.loads(room_store.dumps(room))
    assert type(restored) is PhotoWallRoom and restored.get_state(True, "Ali")["photo"]["card"] == room.card["id"]


# ---------------------------------------------------------------- sources
def test_only_free_licences_and_real_photos_are_accepted():
    for name in ("Public domain", "CC0", "CC BY 4.0", "CC BY-SA 3.0", "CC BY-SA 3.0 de"):
        assert photo_sources.license_is_free(name), name
    for name in ("CC BY-NC 2.0", "CC BY-ND 4.0", "Fair use", "", "All rights reserved"):
        assert not photo_sources.license_is_free(name), name
    assert photo_sources.looks_like_a_photo("Taj_Mahal.jpg", "image/jpeg", 960)
    assert not photo_sources.looks_like_a_photo("Flag_of_India.png", "image/png", 960)
    assert not photo_sources.looks_like_a_photo("Taj_Mahal.svg", "image/svg+xml", 960)
    assert not photo_sources.looks_like_a_photo("Tiny.jpg", "image/jpeg", 200)


def test_download_refuses_unknown_hosts_and_non_images(monkeypatch):
    called = []
    monkeypatch.setattr(photo_sources.requests, "get", lambda *a, **k: called.append(a) or None)
    assert photo_sources.download_photo({"download_url": "https://evil.example/x.jpg"}) is None
    assert photo_sources.download_photo({"download_url": "http://upload.wikimedia.org/x.jpg"}) is None
    assert called == []                                                        # nothing was even requested

    class Page:
        status_code = 200
        headers = {"Content-Type": "text/html"}

        def iter_content(self, size):
            yield b"<html>"
    monkeypatch.setattr(photo_sources.requests, "get", lambda *a, **k: Page())
    assert photo_sources.download_photo({"download_url": "https://upload.wikimedia.org/x.jpg"}) is None


# ---------------------------------------------------------------- AI generator
class FakeClient:
    """Answers the three kinds of request the generator makes."""

    def __init__(self, wrong_key_for=None, arabic_off_for=None):
        self.wrong_key_for = wrong_key_for
        self.arabic_off_for = arabic_off_for      # card index whose Arabic puts the answer elsewhere
        self.prompts = []

    def arabic_index(self, index):
        return (index + 2) % 4 if index == self.arabic_off_for else index

    def complete_json(self, system, user, role="generate", max_tokens=None, list_key=None):
        self.prompts.append(user)
        if list_key == "subjects":
            return {"subjects": ["Alhambra", "Old Thing", "Sagrada Família"]}, {}
        if list_key == "cards":
            cards = []
            for index, name in enumerate(["Alhambra", "Sagrada Família"]):
                arabic_options = ["غرناطة", "برشلونة", "مدريد", "إشبيلية"]
                cards.append({"id": str(index), "points": 300, "hint": "A clue about Spain.",
                              "main": {"type": "multiple_choice", "question": "In which city is this building?",
                                       "options": ["Granada", "Barcelona", "Madrid", "Seville"],
                                       "correct_answer": ["Granada", "Barcelona"][index]},
                              "bonus": {"type": "true_false", "question": f"{name} is in Spain.",
                                        "correct_answer": "True"},
                              "ar": {"hint": "تلميح عن إسبانيا.",
                                     "main": {"question": "في أي مدينة يقع هذا المبنى؟", "options": arabic_options,
                                              "correct_answer": arabic_options[self.arabic_index(index)]},
                                     "bonus": {"question": "يقع في إسبانيا.", "correct_answer": "True"}}})
            return {"cards": cards}, {}
        answers = []                                       # the blind solver
        import json
        for item in json.JSONDecoder().raw_decode(user[user.index('[{'):])[0]:
            key = "True" if item["type"] == "true_false" else ("Granada" if "Alhambra" in item["question"] else "Barcelona")
            if self.wrong_key_for and self.wrong_key_for in item["question"] and item["type"] != "true_false":
                key = "Madrid"
            answers.append({"id": item["id"], "answer": key, "confidence": "high", "ambiguous": False})
        return {"answers": answers}, {}


def fake_sources(monkeypatch):
    def find(subjects, language="english"):
        return [{"subject": s, "extract": f"{s} is a building in Spain.", "article_url": f"https://en.wikipedia.org/wiki/{s}",
                 "photo": {"download_url": "https://upload.wikimedia.org/x.jpg", "width": 960, "height": 640,
                           "author": "A", "license": "CC BY 4.0", "license_url": "", "source_url": "https://c/x"}}
                for s in subjects if s != "Old Thing"]
    monkeypatch.setattr(photo_sources, "find_candidates", find)
    monkeypatch.setattr(photo_sources, "download_photo", lambda photo: (JPEG, ".jpg"))


def run_job(client, request, existing=()):
    job_id = service.jobs.create("photo_cards")
    photo_generator.generate(job_id, client, {}, request, list(existing))
    return service.jobs.get(job_id)


def test_generator_builds_checked_cards_with_photo_credit(monkeypatch):
    fake_sources(monkeypatch)
    job = run_job(FakeClient(), {"category": "Spain", "count": 5, "language": "english"})
    assert job["status"] == "done" and [c["subject"] for c in job["cards"]] == ["Alhambra", "Sagrada Família"]
    first = job["cards"][0]
    assert first["correct_answer"] == "Granada" and first["bonus"]["correct_answer"] == "True"
    assert first["photo"]["license"] == "CC BY 4.0" and first["image"] == JPEG and "candidate" not in first
    assert first["source"]["url"].endswith("/Alhambra")
    # Both languages in one card: the Arabic at the same option place, bonus and hint included.
    assert first["ar"]["correct_answer"] == "غرناطة" and first["ar"]["bonus"]["correct_answer"] == "True"
    assert first["ar"]["hint"] == "تلميح عن إسبانيا." and first["language"] == "english"


def test_generator_asks_for_both_languages_and_the_chosen_points(monkeypatch):
    fake_sources(monkeypatch)
    client = FakeClient(arabic_off_for=0)
    job = run_job(client, {"category": "Spain", "count": 5, "points": "400"})
    # The Alhambra card's Arabic has its answer at another place, so the card is left out.
    assert [c["subject"] for c in job["cards"]] == ["Sagrada Família"]
    assert job["cards"][0]["points"] == 400
    writer = next(p for p in client.prompts if '"ar"' in p)
    assert "BOTH" in writer and "every card is 400" in writer
    assert "400-point" in client.prompts[0]                          # the subjects suit the level too
    mixed = FakeClient()
    run_job(mixed, {"category": "Spain", "count": 5, "points": "mixed"})
    assert "a mix from 100 to 500" in next(p for p in mixed.prompts if '"ar"' in p)


def test_generator_drops_a_card_the_checker_does_not_confirm_and_skips_known_subjects(monkeypatch):
    fake_sources(monkeypatch)
    job = run_job(FakeClient(wrong_key_for="Alhambra"), {"category": "Spain", "count": 5})
    assert [c["subject"] for c in job["cards"]] == ["Sagrada Família"]
    # Subjects that are already cards are never made again: here nothing new is left to make.
    from questionmanagement.ai_engine.client import AIError
    with pytest.raises(AIError):
        run_job(FakeClient(), {"category": "Spain", "count": 5, "subjects": ["Alhambra", "Sagrada Família"]},
                existing=["alhambra", "Sagrada Família"])


# ---------------------------------------------------------------- pages
def test_pages_photo_route_and_admin_gate(client, store, monkeypatch):
    import app as app_module
    assert client.get("/photowall/create_room").status_code == 200
    assert "/photowall/create_room" in client.get("/").get_data(as_text=True)
    availability = client.get("/api/photowall/category_availability?per_category=3").get_json()
    assert availability["required_per_category"] == 3 and availability["categories"]
    assert client.get("/photowall/photo/P9999999").status_code == 404
    assert client.get("/photo_cards").status_code == 302                          # admin only
    assert client.get("/api/photo_cards/jobs/none").status_code == 401

    room = new_room(store, answering="phones")
    app_module.game_rooms["photowall_t1"] = room
    try:
        with client.session_transaction() as sess:
            sess["player_name"] = "Sara"
        page = client.get("/photowall/play/photowall_t1")
        assert page.status_code == 200 and 'id="stage-wall"' in page.get_data(as_text=True)
        with client.session_transaction() as sess:
            token = sess["_csrf_token"]
        send = lambda action, value="": client.post(                               # noqa: E731
            "/photowall/action", data={"room_id": "photowall_t1", "action": action, "value": value},
            headers={"X-CSRFToken": token})
        assert send("pick", first_tile(room)).status_code == 403                  # not Sara's turn to pick
        room.perform("pick", first_tile(room), actor="Ali")
        assert send("reveal_answer").status_code == 403                           # only the host reveals
        answered = send("answer", "B").get_json()
        assert answered["success"] and answered["game_state"]["my_answer"] == "B"
        assert "answer" not in answered["game_state"]["question"]                 # no key before the reveal
        updates = client.get("/api/game_updates/photowall_t1").get_json()
        assert updates["game_state"]["my_answer"] == "B"
    finally:
        app_module.game_rooms.pop("photowall_t1", None)
        app_module.game_status_manager.cleanup_room_data("photowall_t1")


def test_admin_page_lists_saved_cards_and_generation_needs_a_category(client):
    with client.session_transaction() as sess:
        sess["admin_authenticated"] = True
    page = client.get("/photo_cards")
    assert page.status_code == 200
    body = page.get_data(as_text=True)
    assert 'id="photo-generate-form"' in body and "photo_cards.js" in body
    with client.session_transaction() as sess:
        token = sess["_csrf_token"]
    res = client.post("/api/photo_cards/generate", json={"category": ""}, headers={"X-CSRFToken": token})
    assert res.status_code == 400 and not res.get_json()["ok"]
    res = client.post("/api/photo_cards/save", json={"job_id": "none", "indexes": [0]}, headers={"X-CSRFToken": token})
    assert res.status_code == 404


def test_a_typed_player_is_taken_over_from_a_phone_but_never_the_host(client, store):
    """Joining lists the players nobody controls; taking one over is immediate.
    The host's own seat is never offered (see tests/test_player_phones.py)."""
    import app as app_module
    room = new_room(store, answering="phones")
    app_module.game_rooms["photowall_t1"] = room
    try:
        client.get("/join_room")
        with client.session_transaction() as sess:
            token = sess["_csrf_token"]
        page = client.get("/join/photowall_t1").get_data(as_text=True)
        assert 'value="Sara"' in page and 'value="Ali"' not in page
        claim = lambda name: client.post("/join/photowall_t1/claim", data={"seat": name},  # noqa: E731
                                         headers={"X-CSRFToken": token})
        assert claim("Ali").headers["Location"].endswith("/join/photowall_t1")   # the host's seat stays the host's
        assert claim("Sara").headers["Location"].endswith("/player/photowall_t1")
        with client.session_transaction() as sess:
            assert sess["player_name"] == "Sara"
        assert room.players == ["Ali", "Sara"]                       # no second Sara
    finally:
        app_module.game_rooms.pop("photowall_t1", None)
        app_module.game_status_manager.cleanup_room_data("photowall_t1")
        app_module.seat_registry.forget_room("photowall_t1")


def test_a_photo_card_can_be_reported(client, store, monkeypatch):
    import app as app_module
    from questionmanagement import photo_cards
    monkeypatch.setattr(photo_cards, "_store", store)
    monkeypatch.setattr(app_module, "_request_github_sync", lambda reason: (True, ""))
    saved = []
    monkeypatch.setattr(app_module.reported_question_manager, "report_question",
                        lambda data, reporter=None: (saved.append(data) or True, "R9999999"))
    with client.session_transaction() as sess:
        sess["player_name"] = "Ali"
    client.get("/")
    with client.session_transaction() as sess:
        token = sess["_csrf_token"]
    res = client.post("/report_question", data={"question_id": "P0000001", "room_id": "photowall_t1"},
                      headers={"X-CSRFToken": token, "X-Requested-With": "XMLHttpRequest"})
    assert res.status_code == 200 and res.get_json()["success"]
    assert saved and saved[0]["subject"] == "Sight 0"
