"""Rooms saved to disk come back as the same game after a restart.

The disk copy is the fallback when the live room store has no copy (and the
only copy on a local run). It used to rebuild every game as a Knowledge
Columns room, so a Who is the fastest room failed with a server error."""
import json
import os

import pytest

from contents.fastest.fastest_game_room import FastestGameRoom
from contents.game_room.game_room import GameRoom
from contents.game_room.game_status_manager import GameStatusManager
from contents.thehive.hex_game_room import HexGameRoom


@pytest.fixture()
def manager(tmp_path):
    return GameStatusManager(persistence_dir=str(tmp_path))


def fastest_room():
    room = FastestGameRoom("fastest_disk", "Fast", "Host")
    room.add_player("Sam")
    room.current_question = {"id": "Q1", "points": 300, "question": "Q?", "correct_answer": "A"}
    room.question_revealed = room.answer_revealed = True
    room.player_scores["Sam"] = 600
    room.points_awarded = True
    return room


def hive_room():
    room = HexGameRoom("abcd1234", "Hive", "Blue", "Red")
    room.grid = [{"id": i, "points": 100, "state": "neutral", "question": None, "asked": False} for i in range(25)]
    room.grid[3]["state"] = "Red"
    return room


def columns_room():
    room = GameRoom("room_disk", "Cols", "Host")
    room.add_player("Sam")
    return room


@pytest.mark.parametrize("make", [fastest_room, hive_room, columns_room])
def test_every_game_comes_back_as_itself(manager, make):
    room = make()
    assert manager.persist_game_room(room.room_id, room)
    back = manager.load_game_room(room.room_id)
    assert type(back) is type(room)
    assert vars(back) == vars(room)


def test_a_restored_fastest_room_plays_on(manager, client, monkeypatch):
    import app as app_module
    room = fastest_room()
    manager.persist_game_room(room.room_id, room)
    # The routes hold the app's manager: have it read our temporary folder.
    monkeypatch.setattr(app_module.game_status_manager, "load_game_room", manager.load_game_room)
    app_module.game_rooms.pop(room.room_id, None)   # the restart: memory is empty
    with client.session_transaction() as s:
        s["room_id"], s["player_name"] = room.room_id, "Host"
    try:
        resp = client.get(f"/fastest/play/{room.room_id}")
        assert resp.status_code == 200
        assert "Fast" in resp.get_data(as_text=True)
    finally:
        app_module.game_rooms.pop(room.room_id, None)


def test_an_old_format_file_of_another_game_is_treated_as_gone(manager):
    # Old files only kept Knowledge Columns fields.
    old = {"room_id": "fastest_old", "name": "Old", "host": "H", "players": ["H"], "max_players": 10,
           "is_active": True, "current_player": "H", "question_active": False, "categories": [],
           "board": {}, "answered_questions": [], "player_tools": {}}
    with open(os.path.join(manager.rooms_dir, "261201_1200_fastest_old.json"), "w", encoding="utf-8") as f:
        json.dump(old, f)
    assert manager.load_game_room("fastest_old") is None
