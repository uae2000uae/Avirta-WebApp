"""Every question clock starts one second after the question appears."""
import time

from contents.game_room import timing
from contents.game_room.timing import TIMER_LEAD, clock_start, seconds_left, starts_in
from contents.survival.survival_game_room import SurvivalGameRoom
from tests.test_quiz_stage_games import with_board


def test_the_clock_shows_the_full_time_for_the_first_second_then_counts():
    start = clock_start(now=100.0)
    assert start == 100.0 + TIMER_LEAD == 101.0
    assert seconds_left(30, start, now=100.0) == 30 and starts_in(start, now=100.0) == 1.0
    assert seconds_left(30, start, now=100.9) == 30                  # never more than the full time
    assert seconds_left(30, start, now=106.0) == 25 and starts_in(start, now=106.0) == 0.0
    assert seconds_left(30, start, now=200.0) == 0


def test_stage_games_start_their_clock_a_second_after_the_question(monkeypatch):
    monkeypatch.setattr("contents.quiz_stage.quiz_room.increment_use_count", lambda *a, **k: None)
    room = with_board(SurvivalGameRoom("survival_lead", "Test", "Ali", ["geo"], time_limit=20), [100, 200])
    now = [1000.0]
    monkeypatch.setattr(timing.time, "time", lambda: now[0])
    room.perform("show_question")
    state = room.get_state(True)
    assert state["time_left"] == 20 and state["starts_in"] == 1.0
    now[0] += 1.0 + 5                                               # the lead, then five seconds
    state = room.get_state(True)
    assert state["time_left"] == 15 and state["starts_in"] == 0.0


def test_hive_fastest_and_columns_use_the_same_lead(monkeypatch):
    from contents.fastest.fastest_game_room import FastestGameRoom
    from contents.thehive.hex_game_room import HexGameRoom
    import app as app_module
    now = [5000.0]
    monkeypatch.setattr(timing.time, "time", lambda: now[0])

    fastest = FastestGameRoom.__new__(FastestGameRoom)
    fastest.question_revealed, fastest.answer_revealed, fastest.buzz_paused_at = True, False, 0
    fastest.question_started_at = clock_start()
    assert fastest.seconds_left(30) == 30 and fastest.starts_in() == 1.0

    hive = HexGameRoom.__new__(HexGameRoom)
    hive.current_cell_index, hive.question_started_at = 3, clock_start()
    assert hive.seconds_left(30) == 30 and hive.starts_in() == 1.0

    class Room:
        pass
    columns = Room()
    app_module.set_open_question(columns, {"id": "Q1"})
    limit = app_module.question_seconds_left(columns)
    now[0] += 1.0 + 3
    assert app_module.question_seconds_left(columns) == limit - 3
