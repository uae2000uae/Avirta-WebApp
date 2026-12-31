"""Photo Wall: the photo card store, the game, the photo
sources and the AI photo-card generator (Wikipedia and the AI are mocked)."""
import pytest

from contents.accounts import usage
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
    monkeypatch.setattr(game, "record_use", lambda *a, **k: None)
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
    steps = 1 if points <= 200 else 2                               # 100 and 200 photos open in one zoom-out
    assert room.perform("zoom_out") and room.current_value() == points - 50
    if steps == 2:
        assert room.perform("zoom_out")
    assert room.get_state(True, "Ali")["photo"]["scale"] == 1.0
    assert not room.perform("zoom_out")                              # already the whole photo
    assert "zoom_out" not in [a["id"] for a in room.get_state(True, "Ali")["actions"]]
    assert room.perform("hint") and room.get_state(False, "Sara")["hint"] == "A clue."
    worth = points - 50 * (steps + 1)                                # every zoom-out and the hint cost 50
    assert room.current_value() == worth
    assert room.perform("choose", room.current_question["correct_answer"])
    assert room.scores["Ali"] == worth
    assert room.get_state(False, "Sara")["photo"]["credit"]["license"] == "CC BY 4.0"


def test_the_credit_says_what_was_edited_and_names_every_photo(store):
    room = new_room(store)
    assert room.perform("pick", first_tile(room))
    parts = [{"label": "A", "author": "X", "license": "CC0", "license_url": "", "source_url": "https://example.com/x"}]
    room.card["photo"].update(edited="emblem removed", parts=parts)
    assert "credit" not in room.get_state(True, "Ali")["photo"]
    assert room.perform("choose", room.current_question["correct_answer"])
    credit = room.get_state(True, "Ali")["photo"]["credit"]
    assert credit["edited"] == "emblem removed" and credit["parts"] == parts


def test_only_photos_above_200_zoom_out_in_two_steps(store):
    room = new_room(store)
    room.perform("pick", first_tile(room))
    for points, scales in ((100, [1.0]), (200, [1.0]), (300, [1.8, 1.0]), (500, [1.8, 1.0])):
        room.card["points"], room.zoom, room.helps = points, 3, 0
        seen = []
        while room.perform("zoom_out"):
            seen.append(room.get_state(True, "Ali")["photo"]["scale"])
        assert seen == scales and room.current_value() == points - 50 * len(scales)


def test_the_timer_waits_for_the_photo_and_the_gauge_shows_the_current_worth(store):
    room = new_room(store)
    room.perform("pick", first_tile(room))
    room.question_started_at -= 20                                   # a slow photo: 20 seconds pass
    state = room.get_state(True, "Ali")
    assert state["timer_waiting"] and state["time_left"] == room.time_limit
    assert room.perform("photo_ready") and not room.perform("photo_ready")
    state = room.get_state(True, "Ali")
    assert not state["timer_waiting"] and state["time_left"] == room.time_limit
    assert state["progress"] is None and all(chip["label"] != "Worth" for chip in state["chips"])
    points = room.card["points"]
    room.perform("zoom_out")
    assert room.get_state(True, "Ali")["question"]["points"] == points - 50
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
    assert room.perform("bonus") and room.stage == "bonus" and room.current_value() == 150
    assert room.scores["Sara"] == worth - 50                         # going for the bonus costs 50
    assert [a["id"] for a in room.get_state(True, "Ali")["actions"]] == ["reveal_answer"]   # no zoom or hint
    room.perform("choose", "True")
    assert room.scores["Sara"] == worth - 50 + 150
    assert [a["id"] for a in room.get_state(True, "Ali")["actions"]] == ["next"]


def test_bonus_can_be_switched_off_and_the_game_ends_with_a_winner(store):
    room = new_room(store, bonus="off")
    for _ in range(3):
        room.perform("pick", first_tile(room))
        room.perform("choose", room.current_question["correct_answer"])
        assert "bonus" not in [a["id"] for a in room.get_state(True, "Ali")["actions"]]
        room.perform("next")
    assert room.phase == "over" and room.winners() == ["Ali"]


def test_the_wall_always_takes_the_least_played_cards(store):
    usage.record_use(None, "P0000001", 50)                           # one of the two 100-point cards was played a lot
    for _ in range(12):
        assert "P0000001" not in new_room(store).tile_numbers
    for gone in ("cards", "reuse_cards", "answering"):               # the old settings are no longer taken
        with pytest.raises(TypeError):
            PhotoWallRoom("photowall_t2", "Test", "Ali", ["test_sights"], **{gone: "x"})
    assert new_room(store).play_again_args() == {}


def test_only_the_host_records_answers(store):
    room = new_room(store)
    room.perform("pick", first_tile(room))
    assert not room.perform("answer", room.current_question["correct_answer"], actor="Sara")
    assert room.get_state(False, "Sara")["answer_action"] is None
    assert room.get_state(True, "Ali")["answer_action"] == "choose"
    assert room.perform("choose", room.current_question["correct_answer"])
    assert room.scores["Sara"] == 0 and room.scores["Ali"] > 0       # only the player whose turn it is scores


def test_room_survives_the_room_store_round_trip(store):
    room = new_room(store)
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


def test_a_rate_limited_request_waits_and_tries_again(monkeypatch):
    """Wikimedia answers 429 with Retry-After when a client sends too much: that is waited out, not read as "nothing found"."""
    class Answer:
        def __init__(self, status, data=None, headers=None):
            self.status_code, self.data, self.headers = status, data, headers or {}

        def json(self):
            return self.data
    answers = [Answer(429, headers={"Retry-After": "30"}), Answer(200, {"query": {"general": {}}})]
    sent, waits = [], []
    monkeypatch.setattr(photo_sources.requests, "get", lambda url, **k: sent.append(k["headers"]["User-Agent"]) or answers.pop(0))
    monkeypatch.setattr(photo_sources.time, "sleep", waits.append)
    monkeypatch.delenv("PHOTO_SOURCE_USER_AGENT", raising=False)
    monkeypatch.setenv("PHOTO_SOURCE_CONTACT", "https://example.org/contact")
    assert photo_sources._get_json("https://en.wikipedia.org/w/api.php", {}) == {"query": {"general": {}}}
    assert waits == [31] and len(sent) == 2
    # The contact is what earns the higher limit; without one the app says so.
    assert "(https://example.org/contact)" in sent[0] and photo_sources.has_contact()
    monkeypatch.delenv("PHOTO_SOURCE_CONTACT")
    assert not photo_sources.has_contact()
    # Still refused after the last try: an empty answer, and "reachable" asks once without waiting.
    monkeypatch.setattr(photo_sources.requests, "get", lambda url, **k: Answer(429, headers={"Retry-After": "600"}))
    waits.clear()
    assert photo_sources._get_json("https://en.wikipedia.org/w/api.php", {}) == {} and waits == [61, 61]
    waits.clear()
    assert not photo_sources.reachable() and waits == []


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


class RoundsClient(FakeClient):
    """Proposes new subjects each time it is asked and writes one simple card per subject."""

    def __init__(self, rounds, main_type="multiple_choice"):
        super().__init__()
        self.rounds, self.main_type = list(rounds), main_type

    def complete_json(self, system, user, role="generate", max_tokens=None, list_key=None):
        self.prompts.append(user)
        if list_key == "subjects":
            return {"subjects": self.rounds.pop(0) if self.rounds else []}, {}
        if list_key == "cards":
            import json
            items = json.JSONDecoder().raw_decode(user[user.index('[{"id"'):])[0]
            cards = []
            for item in items:
                name = item["name"]
                main = {"type": self.main_type, "question": "What is shown here?", "correct_answer": name,
                        "options": [name, "B", "C", "D"] if self.main_type == "multiple_choice" else [],
                        "acceptable_answers": [name.split()[-1]] if self.main_type == "text" else []}
                arabic = dict(main, question="ماذا يظهر هنا؟")
                cards.append({"id": item["id"], "points": 200, "hint": "", "main": main, "ar": {"hint": "", "main": arabic}})
            return {"cards": cards}, {}
        import json
        items = json.JSONDecoder().raw_decode(user[user.index('[{'):])[0]
        return {"answers": [{"id": i["id"], "answer": i["question"].split("The photo shows: ")[1].split(". ")[0],
                             "confidence": "high", "ambiguous": False} for i in items]}, {}


def test_generator_chooses_more_subjects_until_the_count_is_reached(monkeypatch):
    fake_sources(monkeypatch)                                   # "Old Thing" has no article
    client = RoundsClient([["Old Thing", "Petra"], ["Petra", "Colosseum", "Taj Mahal"]])
    job = run_job(client, {"category": "Sights", "count": 3})
    assert [c["subject"] for c in job["cards"]] == ["Petra", "Colosseum", "Taj Mahal"]
    assert job["lost"]["no_source"] == 1 and "1 no article with a free photo" in job["stage"]
    second = [p for p in client.prompts if p.startswith("Choose")][1]
    assert "Choose 4 subjects" in second and '"old thing","petra"' in second   # 2 still needed; tried ones not repeated
    # Fewer than asked for after every round: the cards made are offered, and the message says so.
    short = run_job(RoundsClient([["Petra"]]), {"category": "Sights", "count": 3})
    assert len(short["cards"]) == 1 and "1 photo cards of the 3 asked for" in short["stage"]


def test_a_failed_later_round_keeps_the_cards_already_made(monkeypatch):
    fake_sources(monkeypatch)
    from questionmanagement.ai_engine.client import AIError

    class FailsSecondTime(RoundsClient):
        def complete_json(self, system, user, role="generate", max_tokens=None, list_key=None):
            if list_key == "subjects" and not self.rounds:
                raise AIError("AI service error HTTP 529")
            return super().complete_json(system, user, role, max_tokens, list_key)
    job = run_job(FailsSecondTime([["Petra"]]), {"category": "Sights", "count": 3})
    assert job["status"] == "done" and [c["subject"] for c in job["cards"]] == ["Petra"]
    assert "Stopped early: AI service error HTTP 529" in job["stage"]
    with pytest.raises(AIError):                               # with nothing made, the error is the result
        run_job(FailsSecondTime([]), {"category": "Sights", "count": 3})
    # A subject proposed again under another name (same article) does not become a second card.
    find = photo_sources.find_candidates
    monkeypatch.setattr(photo_sources, "find_candidates", lambda subjects, language="english": [
        dict(c, subject="Petra", asked=c["subject"]) if c["subject"] == "Rose City" else c for c in find(subjects, language)])
    again = run_job(RoundsClient([["Petra"], ["Rose City", "Colosseum"]]), {"category": "Sights", "count": 3})
    assert [c["subject"] for c in again["cards"]] == ["Petra", "Colosseum"]


def test_generator_allows_people_and_keeps_typed_answers(monkeypatch):
    fake_sources(monkeypatch)
    client = RoundsClient([["Umm Kulthum"]], main_type="text")
    job = run_job(client, {"category": "Singers", "count": 1})
    card = job["cards"][0]
    assert card["type"] == "text" and card["acceptable_answers"] == ["Kulthum"] and card["ar"]["correct_answer"] == "Umm Kulthum"
    assert "People, living or dead" in client.prompts[0] and "Do not choose living people" not in client.prompts[0]
    assert "When the subject is a person" in client.prompts[1]


def test_typed_subjects_are_searched_for_and_a_job_with_no_card_says_why(monkeypatch):
    fake_sources(monkeypatch)
    exact = photo_sources.find_candidates
    monkeypatch.setattr(photo_sources, "find_candidates", lambda subjects, language="english": exact(
        [s for s in subjects if s in ("Burj Khalifa", "Petra")], language))
    monkeypatch.setattr(photo_sources, "suggest_titles", lambda names: {
        n: {"برج خليفة": "Burj Khalifa", "petra jordan": "Petra"}[n] for n in names if n in ("برج خليفة", "petra jordan")})
    monkeypatch.setattr(photo_sources, "reachable", lambda: True)
    client = RoundsClient([])
    job = run_job(client, {"category": "Sights", "count": 10, "subjects": ["برج خليفة", "petra jordan", "Nothing Xyz"]},
                  existing=["petra"])
    # The Arabic name was found; Petra is already a card; only the typed subjects are made (no AI choice).
    assert [c["subject"] for c in job["cards"]] == ["Burj Khalifa"]
    assert job["lost"]["known"] == 1 and job["lost"]["no_source"] == 1
    assert not any(p.startswith("Choose") for p in client.prompts)
    from questionmanagement.ai_engine.client import AIError
    with pytest.raises(AIError, match="No article with a freely licensed photo was found for: Nothing Xyz"):
        run_job(RoundsClient([]), {"category": "Sights", "count": 2, "subjects": ["Nothing Xyz"]})
    monkeypatch.setattr(photo_sources, "reachable", lambda: False)
    monkeypatch.setattr(photo_sources, "has_contact", lambda: False)
    with pytest.raises(AIError, match="did not answer this server.*PHOTO_SOURCE_CONTACT"):
        run_job(RoundsClient([["Nothing Xyz"]]), {"category": "Sights", "count": 2})
    with pytest.raises(AIError, match="found no new subjects"):
        run_job(RoundsClient([]), {"category": "Sights", "count": 2})


FLAG_REQUEST = "Get the official flag for the countries, and ask what country is it."


def test_a_typed_instruction_is_told_apart_from_a_subject():
    read = photo_generator.read_requests
    assert read(FLAG_REQUEST) == ([], FLAG_REQUEST)
    assert read("Alhambra\n\n Paris, Texas \nO Brother, Where Art Thou?") == (
        ["Alhambra", "Paris, Texas", "O Brother, Where Art Thou?"], "")
    assert read("Petra\nAsk which country it is in") == (["Petra"], "Ask which country it is in")
    for line in ("استخدم أعلام الدول العربية واسأل عن اسم الدولة", "أريد صور حيوانات من الخليج",
                 "Please use only Arab landmarks", "The photos should all be of old cars from Italy."):
        assert photo_generator.is_instruction(line), line
    for line in ("Get Out", "برج خليفة", "لا لا لاند", "The Lord of the Rings: The Return of the King", "Washington, D.C.",
                 "Only Murders in the Building", "Get Rich or Die Tryin'", "I Want to Hold Your Hand", "لا تراجع ولا استسلام"):
        assert not photo_generator.is_instruction(line), line


def test_an_instruction_guides_the_ai_and_flags_are_used_only_when_asked_for(monkeypatch):
    fake_sources(monkeypatch)
    find, asked_flags = photo_sources.find_candidates, []
    monkeypatch.setattr(photo_sources, "find_candidates", lambda subjects, language="english", flags=False:
                        asked_flags.append(flags) or find(subjects, language))
    client = RoundsClient([["Flag of Japan", "Flag of Brazil"]])
    job = run_job(client, {"category": "Countries", "count": 2, "instructions": FLAG_REQUEST})
    assert [c["subject"] for c in job["cards"]] == ["Flag of Japan", "Flag of Brazil"] and asked_flags == [True]
    assert FLAG_REQUEST in client.prompts[0] and FLAG_REQUEST in client.prompts[1]
    assert "Flags are allowed for this batch" in client.prompts[0] and "logos, flags" not in client.prompts[0]
    plain = RoundsClient([["Petra"]])
    run_job(plain, {"category": "Countries", "count": 1})
    assert asked_flags[-1] is False and "logos, flags, maps" in plain.prompts[0]
    assert "INSTRUCTIONS FOR THIS BATCH" not in plain.prompts[0]
    # A category about flags needs no instruction.
    named = RoundsClient([["Flag of Japan"]])
    run_job(named, {"category": "Countries Flags", "count": 1})
    assert asked_flags[-1] is True and "Flags are allowed for this batch" in named.prompts[0]
    assert "Read as instructions" in job["stage"] and FLAG_REQUEST in job["stage"]
    for text, wanted in (("Don't use flags or maps", False), ("No maps or flags please", False), ("بدون أعلام", False),
                         ("Don't use maps, use flags", True), ("استخدم أعلام الدول", True), ("Flag of Japan", True)):
        assert photo_generator.wants_flags(text) is wanted, text
    # The flag's picture is a drawing: accepted only in this mode, and other drawings never.
    ok = photo_sources.looks_like_a_photo
    assert ok("Flag of Japan.svg", "image/png", 960, flags=True) and not ok("Flag of Japan.svg", "image/png", 960)
    assert not ok("Map of Japan.svg", "image/png", 960, flags=True)


def test_the_no_photo_message_has_one_full_stop(monkeypatch):
    monkeypatch.setattr(photo_sources, "reachable", lambda: True)
    lost = {"known": 0, "no_source": 1, "not_written": 0, "failed_check": 0, "no_photo": 0}
    message = photo_generator.no_cards_reason(lost, ["Washington, D.C."], True, True)
    assert "found for: Washington, D.C. Check" in message and ".." not in message


def test_the_generate_route_sends_a_sentence_as_an_instruction(store, monkeypatch):
    from flask import Flask
    from contents.admin_controls import photo_routes
    monkeypatch.setattr(service, "jobs", service.Jobs())
    monkeypatch.setattr(service, "build_client", lambda admin: (None, {"model": "m", "label": "L"}))
    sent = []
    monkeypatch.setattr(service, "run_in_background",
                        lambda job_id, fn, client, runtime, req, existing: sent.append(req) or service.jobs.update(job_id, status="done"))

    class Admin:
        def log_event(self, *a, **k): pass
    app = Flask(__name__)
    app.secret_key = "test"
    photo_routes.register_photo_card_routes(app, admin_setup=Admin(), store=store)
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["admin_authenticated"] = True
    for typed in (FLAG_REQUEST, "Petra\nParis, Texas"):
        assert client.post("/api/photo_cards/generate", json={"category": "X", "subjects": typed}).get_json()["ok"]
    assert (sent[0]["subjects"], sent[0]["instructions"]) == ([], FLAG_REQUEST)
    assert (sent[1]["subjects"], sent[1]["instructions"]) == (["Petra", "Paris, Texas"], "")


def test_a_new_category_is_made_by_saving_its_first_cards(store, monkeypatch):
    """Generate for a name that is no category yet, save: the cards land in it and its typed names are kept."""
    from flask import Flask
    from contents.admin_controls import photo_routes
    fake_sources(monkeypatch)
    monkeypatch.setattr(service, "jobs", service.Jobs())        # no job left running by another test
    monkeypatch.setattr(service, "build_client", lambda admin: (RoundsClient([["Petra", "Colosseum"]]), {"model": "m", "label": "L"}))
    monkeypatch.setattr(service, "run_in_background", lambda job_id, fn, *a, **k: fn(job_id, *a, **k))

    class Admin:
        def log_event(self, *a, **k): pass
        def record_stat(self, *a, **k): pass
    app = Flask(__name__)
    app.secret_key = "test"
    photo_routes.register_photo_card_routes(app, admin_setup=Admin(), store=store)
    client = app.test_client()
    with client.session_transaction() as sess:
        sess["admin_authenticated"] = True
    assert client.post("/api/photo_cards/generate", json={"category": "  "}).status_code == 400
    started = client.post("/api/photo_cards/generate", json={"category": "Cats & Dogs", "category_ar": "قطط وكلاب"}).get_json()
    job = client.get(f"/api/photo_cards/jobs/{started['job_id']}").get_json()["job"]
    assert job["status"] == "done" and job["category"] == "Cats & Dogs" and len(job["cards"]) == 2
    # The save goes to the job's category, whatever the page sends.
    saved = client.post("/api/photo_cards/save", json={"job_id": started["job_id"], "indexes": [0, 1], "category": "Other"}).get_json()
    assert saved["saved"] == [0, 1]
    category_id = store.category_id_for("Cats & Dogs")
    assert [c["subject"] for c in store.questions.values() if c["category_id"] == category_id] == ["Petra", "Colosseum"]
    assert store.category_name(category_id) == "Cats & Dogs" and store.category_name(category_id, "ar") == "قطط وكلاب"
    # An existing category keeps its own names when more cards are added to it.
    store.save_category_settings("test_sights", {"en": "Test Sights", "ar": "معالم"})
    assert not store.name_new_category("test_sights", "test sights", "")
    assert store.category_name("test_sights", "ar") == "معالم"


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

    room = new_room(store)
    app_module.game_rooms["photowall_t1"] = room
    try:
        with client.session_transaction() as sess:
            sess["player_name"] = "Sara"
        page = client.get("/photowall/play/photowall_t1")
        assert page.status_code == 200 and 'id="stage-wall"' in page.get_data(as_text=True)
        # The scores strip above the full-width wall: chips in turn order, whoever leads.
        assert 'class="score-strip" id="stage-strip"' in page.get_data(as_text=True)
        room.scores["Sara"] = 100
        state = room.get_state()
        assert state["seats"] == ["Ali", "Sara"] and state["players"][0]["name"] == "Sara"
        room.scores["Sara"] = 0
        with client.session_transaction() as sess:
            token = sess["_csrf_token"]
        send = lambda action, value="": client.post(                               # noqa: E731
            "/photowall/action", data={"room_id": "photowall_t1", "action": action, "value": value},
            headers={"X-CSRFToken": token})
        assert send("pick", first_tile(room)).status_code == 403                  # not Sara's turn to pick
        room.perform("pick", first_tile(room), actor="Ali")
        assert send("reveal_answer").status_code == 403                           # only the host reveals
        assert send("answer", "B").status_code == 403                             # players do not send answers
        updates = client.get("/api/game_updates/photowall_t1").get_json()
        assert "answer" not in updates["game_state"]["question"]                  # no key before the reveal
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
    # A new category needs no existing one picked: "New category" is the default choice, nothing is
    # "required" by the browser, 10 cards are asked for, and every category card offers "Add cards".
    assert 'id="photo-topic-new" name="topic_pick" value="" checked' in body
    form = body[body.index('id="photo-generate-form"'):body.index('id="photo-status"')]
    assert " required" not in form
    assert 'name="count" min="1" max="20" value="10"' in body and "data-add-category=" in body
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
    room = new_room(store)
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
