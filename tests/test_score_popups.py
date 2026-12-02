"""Scores only show as a pop-up over the game: a plain visit to a scores page
goes back to the game with ?scores=1, and the pop-up fetches it with ?popup=1."""
import re

import pytest

import app as app_module
from contents.fastest import fastest_game_room
from contents.fastest.fastest_game_room import FastestGameRoom
from contents.game_room.game_room import GameRoom
from contents.thehive.hex_game_room import HexGameRoom

COLUMNS, FASTEST, HIVE = "room_scores_test", "fastest_scores_test", "hive_scores_test"


@pytest.fixture()
def rooms(client, monkeypatch):
    # Keep the tests from writing event logs, room files or use counts.
    gsm = app_module.game_status_manager
    monkeypatch.setattr(gsm, "add_event", lambda *a, **k: True)
    monkeypatch.setattr(gsm, "persist_game_room", lambda *a, **k: True)
    monkeypatch.setattr(fastest_game_room, "increment_use_count", lambda *a, **k: None)

    columns = GameRoom(COLUMNS, "Scores test", "Host")
    columns.add_player("Sam")
    fastest = FastestGameRoom(FASTEST, "Fast test", "Host")
    fastest.add_player("Sam")
    fastest.current_question = {"id": "QF1", "points": 300, "question": "Q?", "correct_answer": "A"}
    fastest.question_revealed = fastest.answer_revealed = True
    hive = HexGameRoom(HIVE, "Hive test", "Blue", "Red")
    hive.grid = [{"id": i, "points": 100, "state": "neutral", "question": None, "asked": False} for i in range(25)]
    for i in (0, 1):
        hive.grid[i]["state"] = "Red"
    hive.grid[2]["state"] = "Blue"

    app_module.game_rooms.update({COLUMNS: columns, FASTEST: fastest, HIVE: hive})
    with client.session_transaction() as s:
        s["room_id"], s["player_name"] = COLUMNS, "Host"
    yield {"columns": columns, "fastest": fastest, "hive": hive}
    for rid in (COLUMNS, FASTEST, HIVE):
        app_module.game_rooms.pop(rid, None)


def token(client):
    body = client.get("/").get_data(as_text=True)
    return re.search(r'name="csrf-token" content="([0-9a-f]{64})"', body).group(1)


@pytest.mark.parametrize("scores, game", [
    (f"/leaderboard/{COLUMNS}", f"/game_room/{COLUMNS}?scores=1"),
    (f"/fastest/leaderboard/{FASTEST}", f"/fastest/play/{FASTEST}?scores=1"),
    (f"/hex/scores/{HIVE}", f"/hex/play/{HIVE}?scores=1"),
])
def test_a_scores_page_visit_returns_to_the_game_with_the_scores_open(client, rooms, scores, game):
    resp = client.get(scores)
    assert resp.status_code == 302 and resp.headers["Location"].endswith(game)
    popup = client.get(scores + "?popup=1")
    assert popup.status_code == 200
    assert 'class="leaderboard-section"' in popup.get_data(as_text=True)


def test_giving_points_shows_the_scores_over_the_game_once_per_question(client, rooms):
    data = {"room_id": FASTEST, "player_name": "Sam"}
    headers = {"X-CSRFToken": token(client)}
    first = client.post("/fastest/award_points", data=data, headers=headers)
    assert first.headers["Location"].endswith(f"/fastest/play/{FASTEST}?scores=1")
    assert rooms["fastest"].player_scores["Sam"] == 300
    # A second award for the same question is refused.
    client.post("/fastest/award_points", data={"room_id": FASTEST, "player_name": "Host"}, headers=headers)
    assert rooms["fastest"].player_scores.get("Host", 0) == 0
    # The game page now offers Next Question instead of the player buttons.
    body = client.get(f"/fastest/play/{FASTEST}").get_data(as_text=True)
    assert "no-one-button" not in body and "Next Question" in body


def test_hive_scores_count_each_teams_cells_and_points(client, rooms):
    body = client.get(f"/hex/scores/{HIVE}?popup=1").get_data(as_text=True)
    rows = re.findall(r"<tr>\s*<td>.*?</span>\s*(\w+)</td>\s*<td>(\d+)</td>\s*<td>(\d+)</td>", body, re.S)
    assert rows == [("Red", "2", "200"), ("Blue", "1", "100")]
    assert 'data-final="false"' in body


def test_every_game_board_has_a_scores_button(client, rooms):
    for page in (f"/game_room/{COLUMNS}", f"/fastest/play/{FASTEST}", f"/hex/play/{HIVE}"):
        if "fastest" in page:
            with client.session_transaction() as s:
                s["room_id"] = FASTEST
        assert "data-score-popup" in client.get(page).get_data(as_text=True), page


def test_fastest_scores_from_the_menu_offer_the_way_back_not_next_question(client, rooms):
    rooms["fastest"].board = {"geo": {300: [{"id": "QF2", "points": 300}]}}      # the game is not over
    with client.session_transaction() as s:
        s["room_id"], s["player_name"] = FASTEST, "Host"
    after_points = client.get(f"/fastest/leaderboard/{FASTEST}?popup=1").get_data(as_text=True)
    assert "Next Question" in after_points and "Back to the board" not in after_points
    from_menu = client.get(f"/fastest/leaderboard/{FASTEST}?popup=1&from=menu").get_data(as_text=True)
    assert "Next Question" not in from_menu and "Back to the board" in from_menu
