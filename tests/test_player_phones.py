"""Players on their own phones: joining (take a player over, or ask the host),
and what each game shows and allows from the phone page. Every phone is its own
test client, because a browser carries one identity."""
import json

import pytest

import app as app_module
from contents.fastest.fastest_game_room import FastestGameRoom
from contents.game_room.game_room import GameRoom
from contents.ladder.ladder_game_room import LadderGameRoom
from contents.players import seats
from contents.players.seats import SeatRegistry
from contents.survival.survival_game_room import SurvivalGameRoom
from contents.thehive.hex_game_room import HexGameRoom


def q(i, points, qtype="multiple_choice"):
    return {"id": f"Q{i:07d}", "type": qtype, "question": f"Question {i}?", "correct_answer": "A",
            "options": ["A", "B", "C"] if qtype == "multiple_choice" else [], "points": points,
            "use_count": 0, "category_id": "geo", "explanation": "Because."}


def with_board(room, points_list, qtype="multiple_choice"):
    board = {}
    for i, points in enumerate(points_list):
        board.setdefault(points, []).append(q(i, points, qtype))
    room.board = {"geo": board}
    room.total_questions = len(points_list)
    return room


@pytest.fixture()
def quiet(monkeypatch):
    """No event logs, room files or use counts are written."""
    gsm = app_module.game_status_manager
    monkeypatch.setattr(gsm, "add_event", lambda *a, **k: True)
    monkeypatch.setattr(gsm, "persist_game_room", lambda *a, **k: True)
    monkeypatch.setattr(app_module, "increment_use_count", lambda *a, **k: None)
    monkeypatch.setattr("contents.quiz_stage.quiz_room.increment_use_count", lambda *a, **k: None)
    monkeypatch.setattr("contents.fastest.fastest_game_room.increment_use_count", lambda *a, **k: None)
    monkeypatch.setattr("contents.thehive.hex_game_room.increment_use_count", lambda *a, **k: None)


class Phone:
    """One browser: a host's screen or a player's phone."""

    def __init__(self, app, room_id):
        self.client = app.test_client()
        self.room_id = room_id
        self.client.get("/")
        with self.client.session_transaction() as sess:
            self.token = sess["_csrf_token"]

    def post(self, url, **data):
        return self.client.post(url, data=data, headers={"X-CSRFToken": self.token})

    def host(self, name):
        with self.client.session_transaction() as sess:
            sess["room_id"], sess["player_name"] = self.room_id, name
        return self

    def claim(self, seat):
        return self.post(f"/join/{self.room_id}/claim", seat=seat)

    def view(self):
        return self.client.get(f"/api/player/{self.room_id}").get_json()

    def act(self, action, value=None):
        data = {"action": action}
        if value is not None:
            data["value"] = value
        return self.post(f"/api/player/{self.room_id}/action", **data).get_json()


@pytest.fixture()
def table(app, quiet):
    """Put a room in the app and hand out phones for it; cleaned up afterwards."""
    made = []

    def make(room):
        app_module.game_rooms[room.room_id] = room
        made.append(room.room_id)
        return lambda: Phone(app, room.room_id)

    yield make
    for room_id in made:
        app_module.game_rooms.pop(room_id, None)
        app_module.seat_registry.forget_room(room_id)


# ------------------------------------------------------------------ seats
def test_a_seat_goes_to_one_phone_and_frees_itself_when_that_phone_goes_quiet():
    now = [1000.0]
    registry = SeatRegistry(clock=lambda: now[0])
    key = registry.claim("r", "Sara")
    assert key and registry.claim("r", "Sara") is None            # taken
    assert registry.holds("r", "Sara", key) and not registry.holds("r", "Sara", "someone-else")
    now[0] += seats.LIVE_SECONDS + 1                              # the phone stopped polling
    assert not registry.is_taken("r", "Sara")
    other = registry.claim("r", "Sara")
    assert other and not registry.holds("r", "Sara", key)         # the first phone lost it
    registry.release("r", "Sara", other)
    assert registry.holds("r", "Sara", key)                       # free again: back to the phone that asks


def test_join_lists_free_players_and_taking_one_is_immediate(table):
    room = with_board(SurvivalGameRoom("survival_p1", "Test", "Ali", ["geo"]), [100, 200])
    room.add_player("Sara")
    room.add_player("Omar")
    phone = table(room)
    sara, late = phone(), phone()

    assert sara.client.get("/join_room?room=survival_p1").headers["Location"].endswith("/join/survival_p1")
    page = sara.client.get("/join/survival_p1").get_data(as_text=True)
    assert 'value="Sara"' in page and 'value="Omar"' in page and 'value="Ali"' not in page   # never the host

    assert sara.claim("Sara").headers["Location"].endswith("/player/survival_p1")
    assert sara.view()["seat"] == "Sara"
    assert late.client.get("/api/join/survival_p1").get_json()["seats"] == ["Omar"]
    assert late.claim("Sara").headers["Location"].endswith("/join/survival_p1")              # already taken
    assert late.client.get("/api/player/survival_p1").status_code == 409

    # Leaving lets go of the player, who stays in the game for someone else.
    sara.post("/player/survival_p1/leave")
    assert room.players == ["Ali", "Sara", "Omar"]
    assert late.claim("Sara").headers["Location"].endswith("/player/survival_p1")


def test_a_new_player_waits_for_the_host_to_admit_or_reject(table):
    room = with_board(SurvivalGameRoom("survival_p2", "Test", "Ali", ["geo"], lives=2), [100, 200])
    phone = table(room)
    host, noor, zed = phone().host("Ali"), phone(), phone()

    noor.post("/join/survival_p2/request", player_name="Noor")
    zed.post("/join/survival_p2/request", player_name="Zed")
    assert noor.client.get("/api/join/survival_p2").get_json()["request"] == {"status": "waiting", "name": "Noor"}
    assert room.players == ["Ali"]                                 # nobody is in until the host says so

    waiting = host.client.get("/api/join_requests").get_json()
    assert waiting["host"] and [r["name"] for r in waiting["requests"]] == ["Noor", "Zed"]
    assert noor.client.get("/api/join_requests").get_json() == {"host": False, "requests": []}
    ids = {r["name"]: r["id"] for r in waiting["requests"]}
    assert noor.post(f"/api/join_requests/{ids['Noor']}", answer="admit").status_code == 403   # only the host

    assert host.post(f"/api/join_requests/{ids['Noor']}", answer="admit").get_json()["admitted"]
    assert host.post(f"/api/join_requests/{ids['Zed']}", answer="reject").get_json()["admitted"] is False
    assert room.players == ["Ali", "Noor"] and room.lives["Noor"] == 2     # last in the order, a fresh start

    assert noor.client.get("/api/join/survival_p2").get_json()["go"].endswith("/player/survival_p2")
    assert noor.view()["seat"] == "Noor"
    assert zed.client.get("/api/join/survival_p2").get_json()["request"]["status"] == "rejected"

    # A name already in the game is not a new player.
    other = phone()
    other.post("/join/survival_p2/request", player_name="noor")
    assert other.client.get("/api/join/survival_p2").get_json()["request"] is None


# ------------------------------------------------------------------ the games
def test_survival_turn_player_answers_and_a_player_out_of_lives_only_watches(table):
    room = with_board(SurvivalGameRoom("survival_p3", "Test", "Ali", ["geo"], lives=1), [100, 200, 300])
    room.add_player("Sara")
    room.add_player("Omar")
    phone = table(room)
    sara, omar = phone(), phone()
    sara.claim("Sara"), omar.claim("Omar")

    room.current_player = "Sara"
    assert sara.view()["my_turn"] and not omar.view()["my_turn"]
    assert [a["id"] for a in sara.view()["actions"]] == ["show_question"] and omar.view()["actions"] == []
    assert omar.act("show_question")["done"] is False              # not Omar's turn
    opened = sara.act("show_question")
    assert opened["done"] and opened["question"]["answer_action"] == "choose"
    assert opened["question"]["answer"] is None and "Because." not in json.dumps(opened)   # no answer yet
    assert omar.view()["question"]["answer_action"] is None and omar.view()["timer"]["limit"] == 30
    assert omar.act("choose", "A")["done"] is False

    wrong = sara.act("choose", "B")
    assert wrong["done"] and wrong["question"]["answer"] == "A" and wrong["question"]["result"] is False
    assert wrong["out"] is True and room.lives["Sara"] == 0
    assert sara.act("next")["done"] is False                       # closing the turn is the host's
    room.perform("next")
    assert sara.view()["out"] and not sara.view()["my_turn"] and sara.view()["scores"]["rows"][-1]["out"]


def test_ladder_turn_player_banks_or_climbs(table):
    room = with_board(LadderGameRoom("ladder_p1", "Test", "Ali", ["geo"]), [100, 200, 300])
    room.add_player("Sara")
    phone = table(room)
    sara = phone()
    sara.claim("Sara")
    room.current_player = "Sara"
    sara.act("show_question")
    right = sara.act("choose", "A")
    assert {a["id"] for a in right["actions"]} == {"bank", "climb"}
    assert sara.act("bank")["done"] and room.scores["Sara"] == 100


def test_photo_wall_shows_the_open_photo_on_phones(table, tmp_path, monkeypatch):
    from contents.photowall import photowall_game_room as game
    from contents.photowall.photowall_game_room import PhotoWallRoom
    from questionmanagement.photo_cards import PhotoCardStore
    from tests.test_photo_wall import JPEG, card
    monkeypatch.setattr(game, "record_use", lambda *a, **k: None)
    store = PhotoCardStore(str(tmp_path / "photo_cards"))
    for i, points in enumerate([100, 200, 300]):
        assert store.add_card("Test Sights", card(f"Sight {i}", points), JPEG, ".jpg")
    room = PhotoWallRoom("photowall_p1", "Test", "Ali", ["test_sights"],
                         question_types=["multiple_choice", "true_false", "text"], tiles=3)
    room.add_player("Sara")
    assert room.create_board(store)[1]
    phone = table(room)
    sara = phone()
    sara.claim("Sara")

    assert sara.view()["board"]["can_pick"] is False               # Ali's turn
    room.current_player = "Sara"
    board = sara.view()["board"]
    assert board["kind"] == "tiles" and board["can_pick"]
    opened = sara.act("pick", board["columns"][0]["tiles"][0]["id"])
    assert opened["done"] and opened["question"]["text"]
    photo = opened["question"]["photo"]                            # the open tile's photo, zoomed in
    assert photo["src"].startswith("/photowall/photo/") and photo["card"] == room.card["id"]
    assert sara.client.get(photo["src"]).status_code == 200
    assert {"zoom_out", "hint"} <= {a["id"] for a in opened["actions"]}     # her helps, on her turn
    zoomed = sara.act("zoom_out")
    assert zoomed["done"] and room.helps == 1
    assert zoomed["question"]["photo"]["scale"] < photo["scale"]   # zooming out shows on the phone too


def test_columns_pick_answer_and_pull_from_phones(table):
    room = with_board(GameRoom("room_p1", "Test", "Ali", ["geo"]), [100, 200, 300])
    room.add_player("Sara")
    room.add_player("Omar")
    phone = table(room)
    host, sara, omar = phone().host("Ali"), phone(), phone()
    sara.claim("Sara"), omar.claim("Omar")

    room.current_player = "Sara"
    board = sara.view()["board"]
    assert board["can_pick"] and not omar.view()["board"]["can_pick"]
    tile = board["columns"][0]["tiles"][0]["id"]
    assert omar.act("pick", tile)["done"] is False
    assert any(a["id"] == "double" for a in sara.view()["actions"])
    opened = sara.act("pick", tile)
    assert opened["done"] and opened["question"]["answer_action"] == "answer"
    # Each player sees only the tools for their part; a spent or blocked one stays, disabled.
    def ready(view):
        return {a["id"] for a in view["actions"] if not a["disabled"]}
    assert {a["id"] for a in opened["actions"]} == {"change", "extend"}     # the turn player's tools
    assert ready(opened) == {"change", "extend"}
    assert [a["id"] for a in omar.view()["actions"]] == ["pull"]            # the others may pull
    assert "correct_answer" not in json.dumps(opened)

    # The host's screen sees the same question, and the other player may pull it.
    assert host.client.get("/api/game_updates/room_p1").get_json()["open_question"]["id"] == tile
    assert host.client.get("/question/room_p1").status_code == 200
    assert ready(omar.view()) == {"pull"}
    assert sara.act("pull")["done"] is False                       # nobody pulls their own question
    pulled = omar.act("pull")
    assert pulled["done"] and pulled["question"]["answer_action"] == "answer"
    assert sara.view()["question"]["answer_action"] is None and ready(sara.view()) == set()

    after = omar.act("answer", "A")
    assert after["done"] and after["question"] is None and after["flash"]["tone"] == "good"
    points = next(row["score"] for row in after["scores"]["rows"] if row["name"] == "Omar")
    assert points > 0 and room.current_player == "Omar"            # the turn moved on from Sara
    assert host.client.get("/api/game_updates/room_p1").get_json()["open_question"] is None


def test_fastest_first_press_wins_and_a_wrong_answer_reopens_the_button(table):
    room = FastestGameRoom("fastest_p1", "Test", "Ali", ["geo"])
    room.add_player("Sara")
    room.add_player("Omar")
    room.board = {"geo": {100: [q(1, 100)]}}
    room.total_questions = 1
    phone = table(room)
    host, sara, omar = phone().host("Ali"), phone(), phone()
    sara.claim("Sara"), omar.claim("Omar")

    room.get_next_question()
    assert sara.view()["buzz"] is None and sara.act("buzz")["done"] is False     # nothing to press yet
    room.reveal_question()
    assert sara.view()["buzz"]["state"] == "open"
    public = host.client.get("/api/fastest_game_updates/fastest_p1").get_json()
    assert "correct_answer" not in public["current_question"]      # the answer stays on the server

    assert sara.act("buzz")["buzz"] == {"state": "mine", "by": "Sara"}
    assert omar.act("buzz")["done"] is False
    assert omar.view()["buzz"] == {"state": "other", "by": "Sara"} and omar.view()["timer"]["paused"]
    assert host.client.get("/api/fastest_game_updates/fastest_p1").get_json()["buzz_winner"] == "Sara"

    assert sara.post("/fastest/buzz_result", room_id="fastest_p1", result="wrong").status_code == 302
    assert room.buzz_winner == "Sara"                              # a player cannot judge
    host.post("/fastest/buzz_result", room_id="fastest_p1", result="wrong")
    assert sara.view()["buzz"]["state"] == "locked" and omar.view()["buzz"]["state"] == "open"
    assert sara.act("buzz")["done"] is False and omar.act("buzz")["done"]

    host.post("/fastest/buzz_result", room_id="fastest_p1", result="correct")
    assert room.answer_revealed and room.player_scores.get("Omar", 0) == 0     # the answer shows first
    page = host.client.get("/fastest/play/fastest_p1").get_data(as_text=True)
    assert 'data-sfx="points" data-auto-award' in page                               # the host's page presses Omar's name
    host.post("/fastest/award_points", room_id="fastest_p1", player_name="Omar")
    over = omar.view()
    assert room.player_scores["Omar"] == 100 and over["question"]["answer"] == "A"
    assert over["over"] and over["winners"] == ["Omar"] and over["winner_score"] == 100


def test_fastest_a_plain_reveal_leaves_every_name_to_the_host(table):
    room = FastestGameRoom("fastest_p2", "Test", "Ali", ["geo"])
    room.add_player("Sara")
    room.add_player("Omar")
    room.board = {"geo": {100: [q(1, 100)]}}
    room.total_questions = 1
    phone = table(room)
    host, sara = phone().host("Ali"), phone()
    sara.claim("Sara")
    room.get_next_question()
    room.reveal_question()
    assert sara.act("buzz")["done"]
    host.post("/fastest/reveal_answer", room_id="fastest_p2")    # no Correct or Wrong first
    assert room.answer_revealed
    page = host.client.get("/fastest/play/fastest_p2").get_data(as_text=True)
    assert 'data-sfx="points" data-auto-award' not in page                         # nobody is pressed for the host
    host.post("/fastest/award_points", room_id="fastest_p2", player_name="Omar")
    assert room.player_scores["Omar"] == 100 and room.player_scores.get("Sara", 0) == 0


def test_hive_one_captain_per_team_plays_on_their_turn(table):
    room = HexGameRoom("hive_p1", "Test", "Blue", "Red")
    room.grid = [{"id": i, "points": 100, "state": "neutral", "question": None, "asked": False} for i in range(25)]
    room.select_cell = lambda index, uploader: _open_cell(room, index)
    phone = table(room)
    host, blue, red, extra = phone().host("Blue"), phone(), phone(), phone()

    assert extra.client.get("/api/join/hive_p1").get_json() == {"seats": ["Blue", "Red"], "can_request": False, "request": None,
        "players": [{"name": "Blue", "free": True}, {"name": "Red", "free": True}]}
    blue.claim("Blue"), red.claim("Red")
    assert extra.claim("Blue").headers["Location"].endswith("/join/hive_p1")     # one captain per team

    assert blue.view()["board"]["can_pick"] and not red.view()["board"]["can_pick"]
    assert red.act("pick", 3)["done"] is False
    opened = blue.act("pick", 3)
    assert opened["done"] and opened["question"]["answer_action"] == "answer"
    assert red.view()["question"]["answer_action"] is None
    state = extra.client.get("/hex/game_updates/hive_p1").get_json()
    assert state["current_cell_index"] == 3 and "correct_answer" not in state["grid"][3]["question"]

    # A screen that is neither the host's nor the team's phone cannot play.
    assert extra.post("/hex/answer", room_id="hive_p1", answer="A").status_code == 403
    assert red.act("answer", "A")["done"] is False
    done = blue.act("answer", "A")
    assert done["done"] and room.grid[3]["state"] == "Blue" and done["flash"]["tone"] == "good"
    assert red.view()["my_turn"] and host.post("/hex/select_cell", room_id="hive_p1", cell_index=4).get_json()["success"]


def _open_cell(room, index):
    import time
    room.grid[index]["question"] = {"id": "Q1", "question": "Q?", "correct_answer": "A", "options": ["A", "B"],
                                    "points": 100, "type": "multiple_choice"}
    room.current_cell_index = index
    room.question_started_at = time.time()
    return {"success": True, "cell": room.grid[index]}


def test_fastest_wrong_answer_leaves_the_clock_for_the_host_player():
    """Player 1 (the host) and one phone: after the phone answers wrong the
    question stays open for Player 1, so nothing reveals the answer early."""
    from contents.fastest.fastest_game_room import FastestGameRoom
    room = FastestGameRoom('fastest_t', 'T', 'Player 1')
    room.add_player('Shihab')
    room.current_question = {'id': 'q1'}
    room.question_revealed = True
    assert room.buzz('Shihab')
    assert room.buzz_wrong()
    assert not room.everyone_locked()
    assert room.buzz_open()


def test_stage_actions_each_leave_a_status_line():
    """Every stage button the changes do not describe gets its own line."""
    from contents.quiz_stage.quiz_routes import STAGE_ACTION_LINES, record_events

    class Room:
        question_seq, result, scores, current_player, phase, notice = 1, None, {}, 'Sara', 'answer', ''

    events = []
    before = {'seq': 1, 'result': None, 'scores': {}, 'current_player': 'Sara', 'phase': 'answer'}
    for action_id in STAGE_ACTION_LINES:
        record_events('r', Room(), before, lambda *a: events.append(a), action_id)
    assert len(events) == len(STAGE_ACTION_LINES)
    assert all(e[2]['message'] for e in events)


def test_hive_time_up_is_logged_as_time_up():
    from contents.players.adapters import hive_answer_event, hive_pick_event
    events = []
    hive_pick_event(lambda *a: events.append(a), 'r', 'Team A', {'cell': {'points': 200}})
    hive_answer_event(lambda *a: events.append(a), 'r', 'Team A', {'correct': False}, timed_out=True)
    assert [e[2]['message'] for e in events] == ['Team A picked a 200-point cell', 'Team A ran out of time']


def test_join_page_lists_every_player_and_greys_the_taken(table):
    """The host's own player and one held by a phone are listed but cannot be taken."""
    room = HexGameRoom("hive_p2", "Test", "Blue", "Red")
    phone = table(room)
    phone().host("Blue")
    blue, extra = phone(), phone()
    blue.claim("Blue")
    state = extra.client.get("/api/join/hive_p2").get_json()
    assert state["players"] == [{"name": "Blue", "free": False}, {"name": "Red", "free": True}]
    page = extra.client.get("/join/hive_p2").get_data(as_text=True)
    assert 'class="button secondary seat-button" dir="auto" disabled' in page


def test_every_logged_event_type_is_accepted():
    """The game status drops an event whose type it does not know, so every type
    the games log must be on its list."""
    import pathlib
    import re
    from contents.game_room.game_status_manager import GameStatusManager
    root = pathlib.Path(__file__).resolve().parent.parent
    used = set()
    for path in [root / 'app.py', *(root / 'contents').rglob('*.py')]:
        used |= set(re.findall(r"add_(?:game_)?event\([^,]+, '([a-z_]+)'", path.read_text(encoding='utf-8')))
    assert used and used <= GameStatusManager.VALID_EVENT_TYPES, used - GameStatusManager.VALID_EVENT_TYPES
