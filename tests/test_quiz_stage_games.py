"""Survival and The Ladder: turn flow, scoring, winners, storage and routes."""
from contents.game_room import room_store
from contents.ladder.ladder_game_room import LadderGameRoom
from contents.survival.survival_game_room import SurvivalGameRoom


def q(i, points):
    return {"id": f"Q{i:07d}", "type": "text", "question": f"Question {i}?", "correct_answer": "A",
            "options": [], "points": points, "use_count": 0, "category_id": "geo"}


def with_board(room, points_list):
    """Give the room a board without touching the question bank."""
    board = {}
    for i, points in enumerate(points_list):
        board.setdefault(points, []).append(q(i, points))
    room.board = {"geo": board}
    room.total_questions = len(points_list)
    return room


def no_usage_writes(monkeypatch):
    monkeypatch.setattr("contents.quiz_stage.quiz_room.increment_use_count", lambda *a, **k: None)


def play(room, correct):
    """One question for the current player: show, reveal, judge."""
    assert room.perform("show_question")
    assert room.perform("reveal_answer")
    assert room.perform("correct" if correct else "wrong")


def test_survival_wrong_answers_cost_lives_and_last_player_wins(monkeypatch):
    no_usage_writes(monkeypatch)
    room = SurvivalGameRoom("survival_t1", "Test", "Ali", ["geo"], lives=1)
    room.add_player("Sara")
    with_board(room, [100, 200, 300, 400])

    play(room, correct=True)                       # Ali gets the easiest question first
    assert room.lives["Ali"] == 1 and room.current_question["points"] == 100
    assert room.perform("next") and room.current_player == "Sara"

    play(room, correct=False)                      # Sara loses her only life
    assert room.lives["Sara"] == 0
    assert room.perform("next")
    assert room.phase == "over" and room.winners() == ["Ali"]
    assert not room.perform("show_question")       # nothing runs after the game is over


def test_survival_skips_eliminated_players_and_hides_the_answer(monkeypatch):
    no_usage_writes(monkeypatch)
    room = SurvivalGameRoom("survival_t2", "Test", "Ali", ["geo"], lives=1)
    room.add_player("Sara")
    room.add_player("Omar")
    with_board(room, [100] * 6)

    room.perform("show_question")
    state = room.get_state(is_host=False)
    assert "answer" not in state["question"] and state["actions"] == []
    assert not room.perform("correct")             # cannot judge before the answer is shown
    room.perform("reveal_answer")
    assert room.get_state(True)["question"]["answer"] == "A"
    room.perform("wrong")                          # Ali is out
    room.perform("next")
    play(room, correct=True)                       # Sara
    room.perform("next")
    play(room, correct=True)                       # Omar
    room.perform("next")
    assert room.current_player == "Sara"           # Ali is skipped


def test_survival_has_no_score_and_most_lives_win_when_questions_run_out(monkeypatch):
    no_usage_writes(monkeypatch)
    room = SurvivalGameRoom("survival_t5", "Test", "Ali", ["geo"], lives=2)
    room.add_player("Sara")
    with_board(room, [100, 200])
    play(room, correct=True)                       # Ali keeps both lives
    room.perform("next")
    play(room, correct=False)                      # Sara is down to one
    state = room.get_state(True)
    assert state["scoring"] is False
    assert [c["key"] for c in state["columns"]] == ["name", "lives"]
    assert room.scores == {"Ali": 0, "Sara": 0}
    room.perform("next")                           # no questions left
    assert room.phase == "over" and room.winners() == ["Ali"]
    assert room.get_state(True)["winner_note"].startswith("Most lives left")


def test_the_answer_popup_gets_the_explanation_only_after_the_reveal(monkeypatch):
    no_usage_writes(monkeypatch)
    room = LadderGameRoom("ladder_t5", "Test", "Ali", ["geo"])
    with_board(room, [100])
    room.board["geo"][100][0]["explanation"] = "Because A."
    room.perform("show_question")
    assert "explanation" not in room.get_state(True)["question"]
    assert room.get_state(True)["question"]["level"] == 1          # 100 points = level 1 of 5
    assert LadderGameRoom.difficulty_level(500) == 5 and LadderGameRoom.difficulty_level(250) == 2
    room.perform("reveal_answer")
    assert room.get_state(True)["question"]["explanation"] == "Because A."


def test_picking_an_option_judges_the_answer(monkeypatch):
    no_usage_writes(monkeypatch)
    room = SurvivalGameRoom("survival_t3", "Test", "Ali", ["geo"])
    with_board(room, [100, 100])
    for question in room.board["geo"][100]:
        question.update(type="true_false", correct_answer="True")
    room.perform("show_question")
    assert room.perform("choose", "False") and room.result is False and room.lives["Ali"] == 2
    room.perform("next")
    room.perform("show_question")
    assert room.perform("choose", "True") and room.result is True and room.lives["Ali"] == 2


def test_a_player_leaving_on_their_turn_hands_a_clean_turn_to_the_next(monkeypatch):
    no_usage_writes(monkeypatch)
    room = LadderGameRoom("ladder_t0", "Test", "Ali", ["geo"])
    room.add_player("Sara")
    with_board(room, [100, 200, 300])
    play(room, correct=True)
    room.perform("bank")
    room.perform("next")
    play(room, correct=True)                       # Sara has points at risk
    assert room.pot > 0
    room.remove_player("Sara")                     # what /leave_game does, then advance_turn()
    room.advance_turn()
    assert room.current_player == "Ali" and room.phase == "ready" and room.pot == 0


def test_get_ready_shows_the_coming_questions_category_and_difficulty(monkeypatch):
    """While "Get ready" shows, the category and difficulty of the question that will be dealt show too."""
    no_usage_writes(monkeypatch)
    room = SurvivalGameRoom("survival_t9", "Test", "Ali", ["geo"], lives=2)
    with_board(room, [100, 100, 300])
    coming = room.get_state(True)["upcoming"]
    assert coming["level"] == 1 and coming["category"]
    held = room.upcoming["id"]
    assert room.get_state(True)["upcoming"] == coming and room.upcoming["id"] == held   # stays the same pick
    room.perform("show_question")
    assert room.current_question["id"] == held                                      # the one shown is dealt
    assert room.get_state(True)["upcoming"] is None                                 # only while getting ready

    ladder = with_board(LadderGameRoom("ladder_t9", "Test", "Ali", ["geo"]), [100, 200, 300])
    assert ladder.get_state(True)["upcoming"]["level"] == 1
    play(ladder, correct=True)                     # on the 100 rung: the next must be higher
    ladder.phase = "ready"; ladder.current_question = None
    assert ladder.get_state(True)["upcoming"]["level"] == 2
    # the difficulty bar gets only the rungs climbed this turn (level -> points)
    assert ladder.get_state(True)["climbed"] == {1: 100}
    ladder._reset_turn()
    assert ladder.get_state(True)["climbed"] == {}


def test_ladder_bank_keeps_points_and_a_wrong_answer_loses_the_pot(monkeypatch):
    no_usage_writes(monkeypatch)
    room = LadderGameRoom("ladder_t1", "Test", "Ali", ["geo"], rounds=1)
    room.add_player("Sara")
    with_board(room, [100, 100, 200, 200, 300])

    play(room, correct=True)                       # Ali: 100 at risk
    assert room.pot == 100 and room.scores["Ali"] == 0
    assert not room.perform("next")                # must bank or climb first
    assert room.perform("climb") and room.current_question["points"] == 200
    room.perform("reveal_answer")
    room.perform("correct")
    assert room.pot == 300
    assert room.perform("bank") and room.scores["Ali"] == 300 and room.pot == 0
    assert room.perform("next") and room.current_player == "Sara"

    play(room, correct=True)                       # Sara: 100 at risk
    room.perform("climb")
    room.perform("reveal_answer")
    room.perform("wrong")                          # pot lost
    assert room.pot == 0 and room.scores["Sara"] == 0
    assert room.perform("next")
    assert room.phase == "over" and room.winners() == ["Ali"]


def test_ladder_banks_automatically_at_the_top(monkeypatch):
    no_usage_writes(monkeypatch)
    room = LadderGameRoom("ladder_t2", "Test", "Ali", ["geo"], rounds=2)
    with_board(room, [100, 200])
    play(room, correct=True)
    room.perform("climb")
    room.perform("reveal_answer")
    room.perform("correct")                        # no higher question left
    assert room.scores["Ali"] == 300 and room.turn_over
    assert [a["id"] for a in room.get_state(True)["actions"]] == ["next"]


def test_rooms_survive_the_room_store_round_trip():
    for room in (SurvivalGameRoom("survival_t4", "Test", "Ali", ["geo"]),
                 LadderGameRoom("ladder_t3", "Test", "Ali", ["geo"])):
        with_board(room, [100, 200])
        room.perform("show_question")
        restored = room_store.loads(room_store.dumps(room))
        assert type(restored) is type(room)
        assert restored.get_state(True)["question"]["points"] == 100
        assert restored.answered_questions == room.answered_questions


def test_pages_and_live_updates(client, monkeypatch):
    no_usage_writes(monkeypatch)
    assert client.get("/survival/create_room").status_code == 200
    assert client.get("/ladder/create_room").status_code == 200
    home = client.get("/").get_data(as_text=True)
    assert "/survival/create_room" in home and "/ladder/create_room" in home

    import app as app_module
    room = with_board(LadderGameRoom("ladder_t9", "Test", "Ali", ["geo"]), [100, 200])
    app_module.game_rooms["ladder_t9"] = room
    try:
        with client.session_transaction() as sess:
            sess["player_name"] = "Ali"
        page = client.get("/ladder/play/ladder_t9")
        assert page.status_code == 200
        with client.session_transaction() as sess:
            token = sess["_csrf_token"]
        send = lambda action: client.post("/ladder/action", data={"room_id": "ladder_t9", "action": action},
                                          headers={"X-CSRFToken": token})
        res = send("show_question")
        assert res.get_json()["success"] and res.get_json()["game_state"]["phase"] == "question"
        updates = client.get("/api/game_updates/ladder_t9").get_json()
        assert updates["game_state"]["phase"] == "question"
        assert any(e["type"] == "question_selected" for e in updates["events"])
        with client.session_transaction() as sess:
            sess["player_name"] = "Sara"
        assert send("reveal_answer").status_code == 403      # only the host runs the game
    finally:
        app_module.game_rooms.pop("ladder_t9", None)
        app_module.game_status_manager.cleanup_room_data("ladder_t9")


def test_create_form_has_the_columns_format(client):
    """PRJ-018: same fields and defaults as the Knowledge Columns form."""
    columns = client.get("/create_room").get_data(as_text=True)
    for url, setting in (("/survival/create_room", 'name="lives"'), ("/ladder/create_room", 'name="rounds"')):
        page = client.get(url).get_data(as_text=True)
        assert setting in page and "category_availability.js" in page
        for field in ('class="form-group-xx setup-form"', 'id="room_name"', 'id="host_name"', "data-player-list",
                      "</span> Room and players</legend>", 'value="true_false" checked',
                      "</span> Categories</legend>", 'id="category-grid"', "js/setup_form.js"):
            assert field in page and field in columns, field


def test_play_again_prefills_the_players(client):
    page = client.get("/ladder/create_room?host=Ali&players=Sara,Omar").get_data(as_text=True)
    assert 'value="Ali"' in page and 'value="Sara"' in page and 'value="Omar"' in page


def test_game_status_is_hidden_from_the_host_only(client):
    """PRJ-018: the status log shows for joined players, never on the host's screen."""
    import app as app_module
    room = with_board(SurvivalGameRoom("survival_t8", "Test", "Ali", ["geo"]), [100, 200])
    room.add_player("Sara")
    app_module.game_rooms["survival_t8"] = room
    try:
        with client.session_transaction() as sess:
            sess["player_name"] = "Ali"
        assert 'id="status-updates"' not in client.get("/survival/play/survival_t8").get_data(as_text=True)
        with client.session_transaction() as sess:
            sess["player_name"] = "Sara"
        assert 'id="status-updates"' in client.get("/survival/play/survival_t8").get_data(as_text=True)
    finally:
        app_module.game_rooms.pop("survival_t8", None)


def test_top_bar_has_the_game_name_and_commands_are_in_the_logo_menu(client):
    """PRJ-018: game name in the bar; End/Leave Game inside the logo menu, not at the bottom."""
    import app as app_module
    room = with_board(SurvivalGameRoom("survival_t7", "Test", "Ali", ["geo"]), [100, 200])
    room.add_player("Sara")
    app_module.game_rooms["survival_t7"] = room
    try:
        for player, command in (("Ali", "/end_game/survival_t7"), ("Sara", "/leave_game/survival_t7")):
            with client.session_transaction() as sess:
                sess["player_name"] = player
            page = client.get("/survival/play/survival_t7").get_data(as_text=True)
            bar, rest = page.split("</header>", 1)
            assert 'class="game-name"' in bar and "Survival" in bar.split('class="game-name"')[1]
            assert "data-game-menu-toggle" in bar and command in bar.split('id="game-menu"')[1]
            assert command not in rest
    finally:
        app_module.game_rooms.pop("survival_t7", None)


def test_phones_show_the_coming_questions_category_and_difficulty(monkeypatch):
    """The joined screens show the same Category and Difficulty as the host's card, also while getting ready."""
    from contents.players.adapters import QuizStageAdapter
    no_usage_writes(monkeypatch)
    room = with_board(LadderGameRoom("ladder_t10", "Test", "Ali", ["geo"]), [200, 300])
    rows = {row["label"]: row for row in QuizStageAdapter().view(room, "Ali", None)["info"]}
    assert rows["Category | الفئة"]["value"]
    assert rows["Difficulty | الصعوبة"]["level"] == 2 and rows["Difficulty | الصعوبة"]["points"] == 200
    room.perform("show_question")
    rows = {row["label"]: row for row in QuizStageAdapter().view(room, "Ali", None)["info"]}
    assert rows["Difficulty | الصعوبة"]["level"] == 2                       # same question once it is up


def test_phone_top_bar_points_to_the_player_whose_turn_it_is(monkeypatch):
    """After a bank, the next player's phone says it is their turn, not what the last player did."""
    from contents.players.adapters import QuizStageAdapter
    no_usage_writes(monkeypatch)
    room = with_board(LadderGameRoom("ladder_t11", "Test", "Ali", ["geo"]), [100, 200, 300, 400])
    room.add_player("Sara")
    play(room, correct=True)
    assert room.perform("bank")
    room.perform("next")
    assert room.notice                                                     # the room still holds Ali's line
    assert QuizStageAdapter().view(room, "Sara", None)["status"] == "Your turn | دورك"
    assert QuizStageAdapter().view(room, "Ali", None)["status"]["value"] == "Sara"


def test_the_ladder_shows_no_question_count():
    """The Ladder's game card has no "Question 3 / 15" line, on the host or on phones; Survival keeps it."""
    from contents.players.adapters import QuizStageAdapter
    ladder = with_board(LadderGameRoom("ladder_t12", "Test", "Ali", ["geo"]), [100, 200])
    assert ladder.get_state(True)["progress"] is None
    assert all(row["label"] != "Question | السؤال" for row in QuizStageAdapter().view(ladder, "Ali", None)["info"])
    survival = with_board(SurvivalGameRoom("survival_t12", "Test", "Ali", ["geo"]), [100, 200])
    assert survival.get_state(True)["progress"] == "0 / 2"
