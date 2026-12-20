"""Photo card categories: their settings (names, AI prompt, tags, help tools),
how Photo Wall follows them, and the Photo Cards admin page's tabs."""
import json

import pytest

from contents.game_room import room_store
from contents.photowall import photowall_game_room as game
from questionmanagement.ai_engine import photo_generator
from questionmanagement.category_tags import category_tag_filters
from questionmanagement.photo_cards import (MAX_AI_PROMPT, PhotoCardStore, clean_category_settings,
                                            starts_zoomed_out)
from tests.test_photo_wall import JPEG, FakeClient, card, fake_sources, first_tile, new_room, run_job


@pytest.fixture()
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(game, "record_use", lambda *a, **k: None)
    s = PhotoCardStore(str(tmp_path / "photo_cards"))
    for i, points in enumerate([100, 200, 300, 400, 500, 100]):
        assert s.add_card("Test Sights", card(f"Sight {i}", points), JPEG, ".jpg")
    return s


def actions(room):
    return [a["id"] for a in room.get_state(True, "Ali")["actions"]]


# ---------------------------------------------------------------- the store
def test_settings_default_to_both_helps_and_saving_keeps_the_file_readable(store):
    assert store.category_settings("test_sights") == {
        "en": "Test Sights", "ar": "", "ai_prompt": "", "tags": [], "zoom_out": True, "hint": True, "start": "in"}
    assert store.save_category_settings("test_sights", {
        "en": "Sights", "ar": "معالم", "ai_prompt": "Only castles.", "tags": ["places"],
        "zoom_out": False, "hint": True, "start": "out"}) is None
    saved = PhotoCardStore(store.root).category_settings("test_sights")
    assert saved["en"] == "Sights" and saved["start"] == "out" and saved["zoom_out"] is False
    assert store.category_name("test_sights", "ar") == "معالم"
    assert store.category_tag_map() == {"test_sights": ["places"]}
    with open(f"{store.root}/categories.json", encoding="utf-8") as fh:
        assert json.load(fh)["test_sights"]["ai_prompt"] == "Only castles."


def test_a_typed_name_still_finds_its_category_when_settings_hold_lists(store):
    store.save_category_settings("test_sights", {"en": "Sights", "ar": "معالم", "tags": ["places"],
                                                 "ai_prompt": "in"})
    assert store.category_id_for("Sights") == "test_sights"
    assert store.category_id_for("معالم") == "test_sights"
    assert store.category_id_for("in") == "in"          # the AI prompt is not a name


def test_saving_needs_an_english_name_that_no_other_category_has(store):
    assert store.add_card("Other Sights", card("Elsewhere"), JPEG, ".jpg")
    assert store.save_category_settings("other_sights", {"en": "Elsewhere"}) is None
    assert "English name" in store.save_category_settings("test_sights", {"en": "  "})
    assert "already called" in store.save_category_settings("test_sights", {"en": "elsewhere"})
    assert store.category_settings("test_sights")["en"] == "Test Sights"       # nothing changed


def test_unknown_values_fall_back_to_the_defaults():
    clean = clean_category_settings({"start": "sideways", "zoom_out": None, "tags": ["a", 3, ""],
                                     "ai_prompt": "x" * (MAX_AI_PROMPT + 500)})
    assert clean["start"] == "in" and clean["zoom_out"] is True and clean["tags"] == ["a"]
    assert len(clean["ai_prompt"]) == MAX_AI_PROMPT


def test_photo_categories_use_their_own_tags_in_the_create_picker(tmp_path):
    tags_file = tmp_path / "tags.json"
    tags_file.write_text(json.dumps({"tags": {"places": {"en": "Places", "ar": "أماكن", "group": "topic"}},
                                     "categories": {"test_sights": ["places"]}}), encoding="utf-8")
    groups, by_cat = category_tag_filters(["test_sights"], path=str(tags_file), mapping={})
    assert by_cat == {"test_sights": ["other"]}         # the question bank's tags do not apply
    groups, by_cat = category_tag_filters(["test_sights"], path=str(tags_file),
                                          mapping={"test_sights": ["places", "gone"]})
    assert by_cat == {"test_sights": ["places"]} and groups[0]["tags"][0]["en"] == "Places"


def test_photo_categories_never_carry_english_or_arabic_tags(store):
    """Every card is in both languages. The topic tag whose id is "language" is not a language tag."""
    path = f"{store.root}/categories.json"
    with open(path, "w", encoding="utf-8") as fh:      # saved before the language tags were removed
        json.dump({"test_sights": {"en": "Sights", "tags": ["english", "places", "arabic", "language"]},
                   "old": {"en": "Old", "tags": ["arabic"]}}, fh)
    assert store.category_settings("test_sights")["tags"] == ["places", "language"]
    assert store.category_tag_map() == {"test_sights": ["places", "language"]}
    assert store.save_category_settings("test_sights", {"tags": ["arabic", "nature"]}) is None
    with open(path, encoding="utf-8") as fh:
        assert json.load(fh)["test_sights"]["tags"] == ["nature"]


def test_photo_pages_offer_no_language_tags_and_chart_only_tags_in_use(client, monkeypatch):
    from questionmanagement.photo_cards import get_store
    category = next(iter(get_store().categories()))
    monkeypatch.setattr(PhotoCardStore, "_category_file",
                        lambda self: {category: {"en": "Sights", "tags": ["english", "places"]}})
    with client.session_transaction() as sess:
        sess["admin_authenticated"] = True
    body = client.get("/photo_cards").get_data(as_text=True)
    chart = body.split('id="pc-tags-title"')[1].split("</figure>")[0]
    assert "Places" in chart and "Largest first." in chart
    for unused in ("Arabic", "English", "Islamic", "Language"):
        assert unused not in chart, unused
    edit = client.get(f"/photo_cards/category/{category}").get_data(as_text=True)
    assert 'value="places" checked' in edit and 'value="islamic"' in edit
    assert 'value="english"' not in edit and 'value="arabic"' not in edit
    create = client.get("/photowall/create_room").get_data(as_text=True)
    assert 'data-tag="places"' in create and 'data-group="language"' not in create


# ---------------------------------------------------------------- the game
def test_zoom_out_off_keeps_the_photo_zoomed_in_until_the_reveal(store):
    store.save_category_settings("test_sights", {"zoom_out": False, "start": "in"})
    room = new_room(store)
    assert room.perform("pick", first_tile(room))
    assert room.get_state(True, "Ali")["photo"]["scale"] == 3.0
    assert actions(room) == ["hint", "reveal_answer"]
    assert not room._run_action("zoom_out", None) and room.helps == 0
    assert room.perform("reveal_answer")
    assert room.get_state(True, "Ali")["photo"]["scale"] == 1.0      # the answer shows the whole photo


def test_zoom_out_off_can_show_the_whole_photo_from_the_start(store):
    store.save_category_settings("test_sights", {"zoom_out": False, "start": "out"})
    room = new_room(store)
    room.perform("pick", first_tile(room))
    assert room.get_state(True, "Ali")["photo"]["scale"] == 1.0
    assert "zoom_out" not in actions(room) and room.current_value() == room.card["points"]


def test_hint_off_hides_the_hint_and_refuses_it(store):
    store.save_category_settings("test_sights", {"hint": False})
    room = new_room(store)
    room.perform("pick", first_tile(room))
    assert actions(room) == ["zoom_out", "reveal_answer"]
    assert not room.perform("hint") and not room._run_action("hint", None)
    assert room.get_state(False, "Sara")["hint"] is None and room.helps == 0


def test_rules_are_kept_with_the_room_and_old_rooms_keep_both_helps(store):
    store.save_category_settings("test_sights", {"zoom_out": False, "hint": False})
    room = new_room(store)
    restored = room_store.loads(room_store.dumps(room))
    restored.perform("pick", first_tile(restored))
    assert actions(restored) == ["reveal_answer"]
    old = new_room(store)
    del old.__dict__["help_rules"]                     # a room saved before these settings existed
    old.perform("pick", first_tile(old))
    assert actions(old) == ["zoom_out", "hint", "reveal_answer"]


# ---------------------------------------------------------------- the AI prompt
def test_a_category_ai_prompt_reaches_both_generator_prompts(monkeypatch):
    fake_sources(monkeypatch)
    client = FakeClient()
    run_job(client, {"category": "Spain", "count": 5, "ai_prompt": "Only buildings by Gaudí."})
    assert all("Only buildings by Gaudí." in p for p in client.prompts[:2])
    plain = FakeClient()
    run_job(plain, {"category": "Spain", "count": 5})
    assert not any("CATEGORY GUIDANCE" in p for p in plain.prompts)
    assert photo_generator.guidance_block("") == ""


# ---------------------------------------------------------------- the page
def test_admin_page_has_overview_and_three_tabs(client):
    with client.session_transaction() as sess:
        sess["admin_authenticated"] = True
    body = client.get("/photo_cards").get_data(as_text=True)
    assert "At a glance" in body
    for tab in ("photo-panel-categories", "photo-panel-questions", "photo-panel-generator"):
        assert f'aria-controls="{tab}"' in body and f'id="{tab}"' in body
    assert 'id="photo-generate-form"' in body and 'id="photo-card-table"' in body
    assert "/photo_cards/category/" in body and "data-show-category" in body


def test_category_edit_page_saves_and_returns_to_the_categories_tab(client, monkeypatch):
    with client.session_transaction() as sess:
        sess["admin_authenticated"] = True
    from questionmanagement.photo_cards import get_store
    category = next(iter(get_store().categories()))
    page = client.get(f"/photo_cards/category/{category}")
    assert page.status_code == 200
    body = page.get_data(as_text=True)
    assert 'name="ai_prompt"' in body and 'name="zoom_out"' in body and 'name="hint"' in body
    assert "Zoomed in by default" in body and "Zoomed out by default" in body
    saved = {}
    monkeypatch.setattr(PhotoCardStore, "save_category_settings",
                        lambda self, cid, changes: saved.update(cid=cid, **changes))   # keep the real file
    with client.session_transaction() as sess:
        token = sess["_csrf_token"]
    res = client.post(f"/photo_cards/category/{category}", headers={"X-CSRFToken": token}, data={
        "en": "Renamed", "ar": "", "ai_prompt": "Be kind.", "tags": ["places"], "hint": "1", "start": "out",
        "csrf_token": token})
    assert res.status_code == 302 and res.headers["Location"].endswith("/photo_cards#photo-panel-categories")
    assert saved == {"cid": category, "en": "Renamed", "ar": "", "ai_prompt": "Be kind.", "tags": ["places"],
                     "zoom_out": False, "hint": True, "start": "out"}
    assert client.get("/photo_cards/category/no_such_category").status_code == 302


# ---------------------------------------------------------------- the card edit page's zoom frame
def test_only_zoom_out_off_and_zoomed_out_by_default_starts_with_the_whole_photo():
    assert starts_zoomed_out({"zoom_out": False, "start": "out"})
    assert not starts_zoomed_out({"zoom_out": False, "start": "in"})
    assert not starts_zoomed_out({"zoom_out": True, "start": "out"})     # start only counts without Zoom Out
    assert not starts_zoomed_out(clean_category_settings({}))


def test_card_edit_page_turns_the_zoom_frame_off_for_categories_that_start_zoomed_out(client, monkeypatch):
    from questionmanagement.photo_cards import get_store
    real = get_store()
    card_id = next(c["id"] for c in real.questions.values())
    category = real.get_card(card_id)["category_id"]
    with client.session_transaction() as sess:
        sess["admin_authenticated"] = True

    def page_with(settings):
        monkeypatch.setattr(PhotoCardStore, "category_settings",
                            lambda self, cid: clean_category_settings(dict(settings, en=cid)))
        return client.get(f"/photo_cards/edit/{card_id}").get_data(as_text=True)

    body = page_with({"zoom_out": False, "start": "out"})
    assert 'class="photo-focus-picker is-full-view"' in body and 'id="photo-full-view-note">' in body
    assert 'name="focus_x"' in body and "readonly" in body            # the saved point is kept, not cleared
    assert category.casefold() in body                                 # the page knows the names to follow
    body = page_with({"zoom_out": False, "start": "in"})
    assert 'class="photo-focus-picker"' in body and 'id="photo-full-view-note" hidden' in body
    assert 'tabindex="0"' in body                                      # the frame can be moved with the keys
