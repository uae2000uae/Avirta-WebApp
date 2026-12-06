"""New players show on every screen at once (with the join sound), and a reload
keeps the question clock and its bar where they were (Knowledge Columns, The Hive)."""
import re

from contents.game_room.game_room import GameRoom
from contents.thehive.hex_game_room import HexGameRoom
from tests.test_player_phones import table, quiet, with_board  # noqa: F401  (fixtures)


def test_phones_are_told_who_is_in_so_a_new_player_plays_the_join_sound(table):
    room = with_board(GameRoom("room_live1", "Test", "Ali", ["geo"]), [100, 200])
    room.add_player("Sara")
    phone = table(room)
    sara = phone()
    sara.claim("Sara")
    assert sara.view()["joined"] == ["Ali", "Sara"]
    room.add_player("Omar")
    assert sara.view()["joined"] == ["Ali", "Sara", "Omar"]


def test_the_hive_says_which_teams_play_from_a_phone(table):
    room = HexGameRoom("hive_live1", "Test", "Blue", "Red")
    room.grid = [{"id": i, "points": 100, "state": "neutral", "question": None, "asked": False} for i in range(25)]
    phone = table(room)
    screen, red = phone(), phone()
    assert screen.client.get("/hex/game_updates/hive_live1").get_json()["phones"] == []
    red.claim("Red")
    assert screen.client.get("/hex/game_updates/hive_live1").get_json()["phones"] == ["Red"]
    assert red.view()["joined"] == ["Red"]


def test_a_reloaded_columns_question_keeps_its_clock(table, monkeypatch):
    import app as app_module
    from contents.game_room import timing
    room = with_board(GameRoom("room_live2", "Test", "Ali", ["geo"]), [100, 200])
    phone = table(room)
    host = phone().host("Ali")
    now = [1000.0]
    monkeypatch.setattr(timing.time, "time", lambda: now[0])
    question = room.get_available_questions()
    first = next(iter(next(iter(question.values())).values()))[0]
    app_module.set_open_question(room, dict(first))
    with host.client.session_transaction() as sess:
        sess["current_question"] = room.open_question
    now[0] += 1.0 + 7                                          # the lead, then seven seconds
    page = host.client.get("/question/room_live2").get_data(as_text=True)
    found = re.search(r'data-time-left="(\d+)" data-time-max="(\d+)" data-starts-in="([\d.]+)"', page)
    assert found, "the question page gives the clock as it stands"
    left, whole, lead = int(found[1]), int(found[2]), float(found[3])
    assert whole - left == 7 and lead == 0.0
