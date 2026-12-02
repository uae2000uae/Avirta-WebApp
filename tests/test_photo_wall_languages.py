"""Photo Wall in two languages: cards carrying an Arabic block, the language
chosen when the room is created, category names, and the GitHub sync not
re-reading photo files that have not changed."""
import json
import os

import pytest

from contents.admin_controls import github_sync
from contents.game_room import room_store
from contents.photowall import photowall_game_room as game
from contents.photowall.photowall_game_room import PhotoWallRoom
from questionmanagement.photo_cards import PhotoCardStore, card_texts, has_language

JPEG = b"\xff\xd8\xff\xe0 not really a photo"


def bilingual(subject, points=100, arabic=True, **arabic_changes):
    data = {"subject": subject, "points": points, "type": "multiple_choice",
            "question": "Which landmark is this?", "options": [subject, "B", "C", "D"],
            "correct_answer": subject, "explanation": f"It is {subject}.", "hint": "In Europe.",
            "bonus": {"type": "true_false", "question": "It is over 100 m tall.", "correct_answer": "True",
                      "explanation": "It is 330 m tall.", "points": 100},
            "photo": {"width": 960, "height": 640, "author": "A. Author", "license": "CC BY 4.0",
                      "source_url": "https://commons.wikimedia.org/wiki/File:X.jpg"},
            "language": "english"}
    if arabic:
        data["ar"] = {"question": "ما هذا المعلم؟", "options": [f"{subject} ع", "ب", "ج", "د"],
                      "correct_answer": f"{subject} ع", "explanation": "شرح.", "hint": "في أوروبا.",
                      "bonus": {"question": "يزيد ارتفاعه على 100 م.", "correct_answer": "True",
                                "explanation": "ارتفاعه 330 م."}}
        data["ar"].update(arabic_changes)
    return data


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setattr("questionmanagement.usage_ledger.get_totals", lambda: {})
    monkeypatch.setattr(game, "record_use", lambda card_id: None)
    s = PhotoCardStore(str(tmp_path / "photo_cards"))
    for i, points in enumerate([100, 200, 300]):
        assert s.add_card("sights", bilingual(f"Sight {i}", points), JPEG, ".jpg")
    assert s.add_card("sights", bilingual("English only", 400, arabic=False), JPEG, ".jpg")
    with open(os.path.join(s.root, "categories.json"), "w", encoding="utf-8") as fh:
        json.dump({"sights": {"en": "Famous Sights", "ar": "معالم شهيرة"}}, fh, ensure_ascii=False)
    return s


def new_room(store, language, tiles=3):
    room = PhotoWallRoom("photowall_l1", "Test", "Ali", ["sights"], question_types=["multiple_choice"],
                         tiles=tiles, language=language)
    room.add_player("Sara")
    ok = room.create_board(store)[1]
    return room if ok else None


def test_the_store_keeps_a_matching_translation_and_refuses_one_that_does_not_match(store):
    saved = store.get_card("P0000001")
    assert saved["ar"]["question"] == "ما هذا المعلم؟" and saved["ar"]["bonus"]["correct_answer"] == "True"
    assert card_texts(saved, "ar")["hint"] == "في أوروبا." and card_texts(saved, "en")["hint"] == "In Europe."
    assert not has_language(store.get_card("P0000004"), "ar") and has_language(store.get_card("P0000004"), "en")
    # The right option at another place, or another True/False: the translation is dropped.
    moved = store.add_card("sights", bilingual("Moved", options=["ب", "Moved ع", "ج", "د"]), JPEG, ".jpg")
    flipped = store.add_card("sights", bilingual("Flipped", bonus={"question": "س", "correct_answer": "False"}),
                             JPEG, ".jpg")
    assert "ar" not in store.get_card(moved) and "ar" not in store.get_card(flipped)


def test_an_existing_card_can_be_given_its_arabic_later(store):
    arabic = bilingual("English only")["ar"]
    assert not store.set_translation("P0000004", "ar", dict(arabic, correct_answer="ب"))   # wrong place
    assert not store.set_translation("P0000004", "en", arabic)                              # its own language
    assert store.set_translation("P0000004", "ar", arabic)
    assert has_language(PhotoCardStore(store.root).get_card("P0000004"), "ar")


def test_an_arabic_game_asks_everything_in_arabic(store):
    room = new_room(store, "ar")
    assert room.language == "ar"
    state = room.get_state(True, "Ali")
    assert state["wall"][0]["category"] == "معالم شهيرة" and state["language"] == "ar"
    tile = next(t["id"] for t in state["wall"][0]["tiles"])
    assert tile != "P0000004"                       # a card without Arabic never reaches the wall
    room.perform("pick", tile)
    question = room.get_state(True, "Ali")["question"]
    assert question["text"] == "ما هذا المعلم؟" and question["category"] == "معالم شهيرة"
    assert all(c["label"].endswith("ع") or len(c["label"]) == 1 for c in question["choices"])
    room.perform("hint")
    assert room.get_state(True, "Ali")["hint"] == "في أوروبا."
    assert room.perform("choose", f"{room.card['subject']} ع") and room.result is True
    assert room.perform("bonus")
    assert room.get_state(True, "Ali")["question"]["text"] == "يزيد ارتفاعه على 100 م."


def test_an_english_game_uses_every_card_and_english_names(store):
    room = new_room(store, "en", tiles=4)
    state = room.get_state(True, "Ali")
    assert state["wall"][0]["category"] == "Famous Sights"
    assert len(state["wall"][0]["tiles"]) == 4
    room.perform("pick", state["wall"][0]["tiles"][0]["id"])
    assert room.get_state(True, "Ali")["question"]["text"] == "Which landmark is this?"


def test_an_arabic_game_needs_enough_arabic_cards(store):
    assert new_room(store, "ar", tiles=4) is None       # only 3 cards have Arabic


def test_a_room_saved_before_languages_existed_plays_in_english(store):
    room = new_room(store, "en")
    for attr in ("language", "category_names"):
        room.__dict__.pop(attr)
    restored = room_store.loads(room_store.dumps(room))
    assert restored.language == "en" and restored.category_names == {}
    restored.perform("pick", restored.get_state(True, "Ali")["wall"][0]["tiles"][0]["id"])
    assert restored.get_state(True, "Ali")["question"]["category"] == "Sights"


def test_availability_counts_only_cards_in_the_chosen_language(store, monkeypatch):
    import contents.photowall.photowall as photowall
    monkeypatch.setattr(photowall, "get_store", lambda: store)
    from flask import Flask
    app = Flask(__name__)
    app.secret_key = "t"
    photowall.register_photowall_routes(app, {}, None, lambda *a, **k: None, None, store=store)
    test = app.test_client()
    english = test.get("/api/photowall/category_availability?per_category=4&language=en").get_json()
    arabic = test.get("/api/photowall/category_availability?per_category=4&language=ar").get_json()
    assert english["categories"]["sights"] == {"count": 4, "enough": True}
    assert arabic["categories"]["sights"] == {"count": 3, "enough": False}


def test_sync_does_not_read_files_that_still_match_github(tmp_path, monkeypatch):
    root = tmp_path / "project"
    photos = root / "contents" / "photo_cards" / "images"
    photos.mkdir(parents=True)
    (photos / "P0000001.jpg").write_bytes(b"photo one")
    (photos / "P0000002.jpg").write_bytes(b"photo two")
    monkeypatch.setattr(github_sync, "_baselines", {})
    monkeypatch.setattr(github_sync, "_sha_cache", {})
    github_sync.capture_baseline(str(root))
    assert github_sync._read_all(str(root)) == {}              # nothing changed: nothing read
    (photos / "P0000003.jpg").write_bytes(b"a new photo")
    assert list(github_sync._read_all(str(root))) == ["contents/photo_cards/images/P0000003.jpg"]
