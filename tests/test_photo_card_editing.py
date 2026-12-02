"""Editing a saved photo card: texts in both languages, bonus, category, credit,
zoom point and a new photo; plus the admin page's filters, popup and edit link."""
import io
import os

import pytest
from PIL import Image
from werkzeug.datastructures import MultiDict

from contents.admin_controls.photo_routes import edit_changes
from questionmanagement.photo_cards import PhotoCardStore, prepare_photo

JPEG = b"\xff\xd8\xff\xe0 not really a photo"


def picture(width, height, fmt="PNG"):
    out = io.BytesIO()
    Image.new("RGBA" if fmt == "PNG" else "RGB", (width, height), (200, 30, 30, 255) if fmt == "PNG" else (200, 30, 30)).save(out, fmt)
    return out.getvalue()


def saved_card():
    return {"subject": "Petra", "points": 200, "type": "multiple_choice", "question": "Which site is this?",
            "options": ["Petra", "Hegra", "Palmyra", "Baalbek"], "correct_answer": "Petra",
            "explanation": "It is Petra.", "hint": "In Jordan.",
            "bonus": {"type": "true_false", "question": "It is carved in rock.", "correct_answer": "True", "points": 100},
            "photo": {"width": 960, "height": 640, "author": "A", "license": "CC BY 4.0", "source_url": "https://c/x",
                      "focus": [0.5, 0.4]},
            "language": "english",
            "ar": {"question": "ما هذا الموقع؟", "options": ["البتراء", "الحجر", "تدمر", "بعلبك"],
                   "correct_answer": "البتراء", "explanation": "إنه البتراء.", "hint": "في الأردن.",
                   "bonus": {"question": "منحوت في الصخر.", "correct_answer": "True"}}}


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setattr("questionmanagement.usage_ledger.get_totals", lambda: {})
    s = PhotoCardStore(str(tmp_path / "photo_cards"))
    assert s.add_card("Sights", saved_card(), JPEG, ".jpg") == "P0000001"
    return s


def form(**changes):
    """The edit form as the page sends it for the saved card, with some fields changed."""
    data = {"subject": "Petra", "category": "Sights", "points": "200", "active": "1", "type": "multiple_choice",
            "question": "Which site is this?", "opt1": "Petra", "opt2": "Hegra", "opt3": "Palmyra", "opt4": "Baalbek",
            "correct_index": "0", "explanation": "It is Petra.", "hint": "In Jordan.",
            "has_bonus": "1", "b_type": "true_false", "b_question": "It is carved in rock.", "b_tf_answer": "True",
            "b_explanation": "",
            "tr_question": "ما هذا الموقع؟", "tr_opt1": "البتراء", "tr_opt2": "الحجر", "tr_opt3": "تدمر",
            "tr_opt4": "بعلبك", "tr_explanation": "إنه البتراء.", "tr_hint": "في الأردن.",
            "tr_b_question": "منحوت في الصخر.", "tr_b_explanation": "",
            "focus_x": "0.5", "focus_y": "0.4", "author": "A", "license": "CC BY 4.0", "license_url": "",
            "source_url": "https://c/x"}
    data.update(changes)
    return MultiDict({k: v for k, v in data.items() if v is not None})


def test_editing_texts_points_and_both_languages(store):
    card = store.get_card("P0000001")
    assert store.update_card("P0000001", edit_changes(form(
        points="400", question="Which ancient city is this?", correct_index="1", opt2="Hegra (Mada'in Salih)",
        tr_opt2="الحجر (مدائن صالح)", hint="Carved by the Nabataeans.", focus_x="0.9", focus_y="-1"), card)) is None
    saved = PhotoCardStore(store.root).get_card("P0000001")
    assert saved["points"] == 400 and saved["question"] == "Which ancient city is this?"
    assert saved["correct_answer"] == "Hegra (Mada'in Salih)"
    assert saved["ar"]["correct_answer"] == "الحجر (مدائن صالح)"        # the right option moved in both languages
    assert saved["hint"] == "Carved by the Nabataeans." and saved["bonus"]["points"] == 100
    assert saved["photo"]["focus"] == [0.9, 0.0] and saved["photo"]["author"] == "A"
    assert "updated_at" in saved


def test_an_edit_that_breaks_a_language_is_refused_and_changes_nothing(store):
    card = store.get_card("P0000001")
    error = store.update_card("P0000001", edit_changes(form(tr_opt3=""), card))
    assert error and "Arabic" in error
    error = store.update_card("P0000001", edit_changes(form(opt2="Petra"), card))     # two identical options
    assert error and "main question" in error
    assert PhotoCardStore(store.root).get_card("P0000001")["options"][1] == "Hegra"


def test_bonus_and_arabic_can_be_removed_and_the_type_changed(store):
    card = store.get_card("P0000001")
    changes = edit_changes(form(has_bonus=None, tr_question="", type="text", correct_index=None,
                                text_answer="Petra", acceptable="Raqmu\nالبتراء"), card)
    assert store.update_card("P0000001", changes) is None
    saved = store.get_card("P0000001")
    assert saved["type"] == "text" and saved["options"] == [] and saved["acceptable_answers"] == ["Raqmu", "البتراء"]
    assert saved["bonus"] is None and "ar" not in saved


def test_moving_a_card_to_another_category(store):
    card = store.get_card("P0000001")
    assert store.update_card("P0000001", edit_changes(form(category="Arab Heritage"), card)) is None
    reloaded = PhotoCardStore(store.root)
    assert reloaded.get_card("P0000001")["category_id"] == "arab_heritage"
    assert not os.path.exists(os.path.join(store.cards_dir, "sights.json"))


def test_a_category_name_means_its_existing_category(store):
    import json
    with open(os.path.join(store.root, "categories.json"), "w", encoding="utf-8") as fh:
        json.dump({"movies_and_tv": {"en": "Movies & TV", "ar": "أفلام ومسلسلات"}}, fh, ensure_ascii=False)
    assert store.category_id_for("Movies & TV") == "movies_and_tv"          # not "movies_&_tv"
    assert store.category_id_for("أفلام ومسلسلات") == "movies_and_tv"
    assert store.category_id_for("sights") == "sights" and store.category_id_for("SIGHTS") == "sights"
    assert store.category_id_for("Brand New Topic") == "brand_new_topic"
    card = store.get_card("P0000001")
    assert store.update_card("P0000001", edit_changes(form(category="Movies & TV"), card)) is None
    assert store.get_card("P0000001")["category_id"] == "movies_and_tv"
    assert store.add_card("Movies & TV", saved_card(), JPEG, ".jpg")
    assert not os.path.exists(os.path.join(store.cards_dir, "movies_&_tv.json"))


def test_a_new_photo_is_resized_stored_and_the_old_file_removed(store):
    old = store.image_path("P0000001")
    card = store.get_card("P0000001")
    assert store.update_card("P0000001", edit_changes(form(), card), picture(2048, 1024)) is None
    new = store.image_path("P0000001")
    assert new != old and not os.path.exists(old) and new.endswith(".jpg")
    photo = store.get_card("P0000001")["photo"]
    assert (photo["width"], photo["height"]) == (1024, 512)
    with Image.open(new) as stored:
        assert stored.size == (1024, 512) and stored.format == "JPEG"
    assert store.update_card("P0000001", edit_changes(form(), card), b"not a picture")
    assert store.image_path("P0000001") == new                      # a refused upload keeps the photo


def test_prepare_photo_keeps_small_photos_and_reads_formats():
    small = prepare_photo(picture(300, 200, "JPEG"))
    assert (small["width"], small["height"]) == (300, 200) and small["extension"] == ".jpg"
    assert prepare_photo(b"") is None


def test_admin_page_has_filters_popup_tags_and_edit_links(client):
    with client.session_transaction() as sess:
        sess["admin_authenticated"] = True
    body = client.get("/photo_cards").get_data(as_text=True)
    assert 'id="photo-filter-category"' in body and 'id="photo-filter-points"' in body
    assert 'id="photo-dialog"' in body and "data-photo-src=" in body
    assert 'name="topic_pick"' in body and 'name="points"' in body and 'name="language"' not in body
    assert "/photo_cards/edit/P0000001" in body
    page = client.get("/photo_cards/edit/P0000001")
    assert page.status_code == 200
    html = page.get_data(as_text=True)
    assert 'name="tr_question"' in html and 'id="photo-focus-picker"' in html and 'name="new_photo"' in html
    assert client.get("/photo_cards/edit/P9999999").status_code == 302
    with client.session_transaction() as sess:
        sess["admin_authenticated"] = False
    assert client.get("/photo_cards/edit/P0000001").status_code == 302                 # admin only
