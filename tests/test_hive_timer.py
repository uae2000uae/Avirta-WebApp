"""The Hive's countdown: running out of time counts as a miss."""
from contents.thehive.hex_game_room import HexGameRoom


def _room_with_question():
    room = HexGameRoom("t1", "Test", "Blue", "Red")
    room.grid = [{"id": i, "points": 100, "state": "neutral", "question": None, "asked": False} for i in range(25)]
    cell = room.grid[0]
    cell["question"] = {"id": "q1", "question": "2 + 2?", "options": ["3", "4"], "correct_answer": "4"}
    room.current_cell_index = 0
    return room, cell


def test_an_empty_answer_is_never_right():
    room, _ = _room_with_question()
    assert room._validate_answer({"correct_answer": "4"}, "") is False
    assert room._validate_answer({"correct_answer": "4"}, "   ") is False


def test_time_up_passes_the_turn_and_leaves_the_cell_free(monkeypatch):
    monkeypatch.setattr("contents.thehive.hex_game_room.increment_use_count", lambda *a, **k: None)
    room, cell = _room_with_question()
    team = room.current_team_turn
    result = room.submit_answer(team, "")
    assert result["success"] and result["correct"] is False
    assert result["correct_answer"] == "4"
    assert cell["state"] not in ("Blue", "Red")
    assert room.current_team_turn != team


def test_the_board_page_has_the_fastest_timer(client):
    import app as app_module
    room = HexGameRoom("hive_timer_page", "Test", "Blue", "Red")
    app_module.game_rooms["hive_timer_page"] = room
    try:
        html = client.get("/hex/play/hive_timer_page").get_data(as_text=True)
    finally:
        app_module.game_rooms.pop("hive_timer_page", None)
    assert 'id="hive_timer"' in html and 'class="timer-bar"' in html
    import app as app_module
    seconds = int(app_module.admin_setup.game_settings.get('default_time_limit', 30))
    assert f'<span id="timer" data-max="{seconds}">{seconds:02d}</span>' in html and f"HIVE_SECONDS = {seconds};" in html
