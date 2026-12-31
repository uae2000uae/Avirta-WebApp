"""Knowledge Columns: live scores on the board and tiles that show who won them."""
import re

import pytest

import app as app_module
from contents.game_room.game_room import GameRoom
from contents.game_room.room_store import decode, encode

ROOM = "room_live_board"


def question(qid, points, **extra):
    return {"id": qid, "category_id": "cars", "points": points, "type": "text",
            "question": f"Question {qid}?", "correct_answer": "Mazda", **extra}


@pytest.fixture()
def room(client, monkeypatch):
    # Keep the test from writing event logs or use counts.
    monkeypatch.setattr(app_module, "add_game_event", lambda *a, **k: None)
    monkeypatch.setattr(app_module, "increment_use_count", lambda *a, **k: None)
    r = GameRoom(ROOM, "Live board", "Host")
    r.add_player("Sam")
    r.board = {"cars": {200: [question("Q200", 200)], 100: [question("Q100", 100)]}}
    app_module.game_rooms[ROOM] = r
    with client.session_transaction() as s:
        s["room_id"], s["player_name"] = ROOM, "Host"
    yield r
    app_module.game_rooms.pop(ROOM, None)


def token(client):
    body = client.get("/").get_data(as_text=True)
    return re.search(r'name="csrf-token" content="([0-9a-f]{64})"', body).group(1)


def play(client, room, points, verdict):
    headers = {"X-CSRFToken": token(client)}
    client.post("/select_question", headers=headers, data={
        "category_id": "cars", "points": points, "acting_player": room.current_player})
    client.post("/evaluate_answer", headers=headers, data={"evaluation": verdict})


def board(client):
    return client.get(f"/game_room/{ROOM}").get_data(as_text=True)


def tile(body, qid):
    return re.search(r'<button[^>]*data-question-id="%s".*?</button>' % qid, body, re.S).group(0)


def scores(body):
    return re.findall(r'data-player="([^"]+)".*?class="score-value">(\d+)<', body, re.S)


def test_board_shows_every_score_and_whose_turn_it_is(client, room):
    assert scores(board(client)) == [("Host", "0"), ("Sam", "0")]
    play(client, room, 200, "correct")
    body = board(client)
    assert scores(body) == [("Host", "200"), ("Sam", "0")]
    lit = re.search(r'<li class="score-chip is-turn" data-player="([^"]+)" aria-current="true"', body)
    assert lit.group(1) == "Sam" and body.count("score-chip is-turn") == 1


def test_played_tiles_show_the_winner_or_a_dash(client, room):
    play(client, room, 200, "correct")
    play(client, room, 100, "incorrect")
    body = board(client)
    won, missed = tile(body, "Q200"), tile(body, "Q100")
    assert "is-won" in won and "<strong>P1</strong>" in won and "won by Host" in won
    assert "is-missed" in missed and "<strong>–</strong>" in missed


def test_a_changed_question_still_marks_the_tile_it_was_picked_from(client, room):
    room.select_question("cars", 200, "Host", None, "Q200")
    swapped = question("Q999", 200)                    # Change Question: not on the board
    app_module.settle_answer(ROOM, room, swapped, "Host", is_correct=True, evaluator="Host")
    assert room.tile_results == {"Q200": {"player": "Host", "is_correct": True}}
    assert room.last_answer["tile"] == "Q200" and room.last_answer["points"] == 200


def test_the_outcome_handed_to_the_animation_matches_the_answer(client, room):
    play(client, room, 200, "correct")
    body = board(client)
    assert re.search(r'const outcome = \{"player": "Host", "points": 200, "tile": "Q200"\}', body)
    assert "const outcome" not in board(client)        # once only, like the popup


def test_double_points_leaves_every_tile_in_its_place(client, room):
    play(client, room, 200, "incorrect")
    room.board["cars"][150] = [question("Q150", 150)]
    order = lambda: re.findall(r'data-question-id="(\w+)"', board(client))
    before = order()
    room.player_tools[room.current_player]["double_points"]["active"] = True
    assert "300!" in board(client) and order() == before == ["Q200", "Q150", "Q100"]


def test_a_player_who_left_keeps_the_win_without_a_badge(client, room):
    play(client, room, 200, "correct")
    room.players.remove("Host")
    assert app_module.tile_marks(room)["Q200"] == {"player": "Host", "is_correct": True, "badge": ""}


def test_rooms_saved_before_this_still_open(client, room):
    for name in ("open_tile", "tile_results", "last_answer"):
        room.__dict__.pop(name, None)
    room.answered_questions = {"Q200"}
    played = tile(board(client), "Q200")
    assert "disabled" in played and "<strong>200</strong>" in played


def test_tile_winners_survive_the_room_store(client, room):
    play(client, room, 200, "correct")
    assert decode(encode(room)).tile_results == room.tile_results


def test_an_answer_with_an_apostrophe_can_be_clicked(client, room):
    app_module.set_open_question(room, question(
        "QMC", 100, type="multiple_choice", options=["I'm Lovin' It", "Just Do It"]))
    body = client.get(f"/question/{ROOM}").get_data(as_text=True)
    assert 'data-answer="I&#39;m Lovin&#39; It" onclick="submitAnswer(this.dataset.answer, this)"' in body


def test_tools_are_locked_not_hidden_once_the_answer_shows(client, room):
    app_module.set_open_question(room, question("Q100", 100))
    body = client.get(f"/question/{ROOM}").get_data(as_text=True)
    assert 'id="tools-tray"' in body and "lockQuestionTools();" in body
    script = client.get("/static/js/script.js").get_data(as_text=True)
    assert "tray.hidden" not in body and "tray.hidden" not in script


REVEAL = "AvirtaUI.openScores()"


def test_the_winner_opens_by_itself_when_the_game_is_finished(client, room):
    play(client, room, 200, "correct")
    assert REVEAL not in board(client)                 # one question left
    play(client, room, 100, "incorrect")
    last = board(client)
    assert 'data-board-completed="true"' in last and REVEAL in last
    assert "'avirta:answer-closed', () => setTimeout(reveal" in last    # after the last result
    again = board(client)                              # a reload shows it straight away
    assert "'DOMContentLoaded', reveal" in again and 'id="answer-popup"' not in again
    popup = client.get(f"/leaderboard/{ROOM}?popup=1").get_data(as_text=True)
    assert re.search(r'class="winner-name"[^>]*>Host<', popup)
    assert "showGameOverModal" not in last             # no step in between


def test_the_winner_waits_for_the_last_answer(client, room):
    play(client, room, 200, "correct")
    client.post("/select_question", headers={"X-CSRFToken": token(client)}, data={
        "category_id": "cars", "points": 100, "acting_player": room.current_player})
    assert room.is_board_completed()                   # its tile already counts as played
    body = board(client)
    assert 'data-board-completed="false"' in body and REVEAL not in body


def test_a_room_without_questions_has_no_winner(client, room):
    room.board = {}
    assert REVEAL not in board(client)
