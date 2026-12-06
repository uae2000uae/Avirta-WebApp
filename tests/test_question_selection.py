"""Question picking: least-used first using real play counts, varied ties, no repeats in a game."""
import json
import os
import random

from contents import game_board_creator as gbc
from contents.thehive.hex_game_room import HexGameRoom
from contents.accounts import usage
from questionmanagement.categories_questions.question_uploader import QuestionUploader


def q(i, points=100, uses=0, qtype="multiple_choice"):
    return {"id": f"Q{i:04d}", "type": qtype, "question": f"Question {i}?", "correct_answer": "A",
            "options": ["A", "B", "C", "D"], "points": points, "_uses": uses}


def counts_of(pool):
    """The play counts an account would hold for these questions (unplayed ones are left out)."""
    return {x["id"]: x["_uses"] for x in pool if x["_uses"]}


def write_category(folder, name, questions):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, f"{name}.json"), "w", encoding="utf-8") as fh:
        json.dump(questions, fh)


def test_play_counts_are_never_written_to_the_question_files(tmp_path):
    folder = str(tmp_path / "questions")
    old = dict(q(1), use_count=2)                        # a file from before accounts
    del old["_uses"]
    write_category(folder, "geo", [old])
    from contents.accounts import migration
    assert migration.claim_legacy_usage("admin", [folder], str(tmp_path / "no-ledgers"))   # the old counts were moved
    up = QuestionUploader(folder)
    up.load_questions()
    ok, _ = up.update_question("Q0001", {"question": "Edited?"})
    assert ok
    saved = json.load(open(os.path.join(folder, "geo.json"), encoding="utf-8"))[0]
    assert saved["question"] == "Edited?" and "use_count" not in saved


def test_least_used_first_and_ties_are_shuffled():
    pool = [q(i, uses=0) for i in range(30)] + [q(100, uses=3), q(101, uses=1)]
    counts = counts_of(pool)
    orders = {tuple(x["id"] for x in gbc.least_used_first(pool, use_counts=counts)[:30]) for _ in range(5)}
    assert len(orders) > 1                                   # ties come out in different orders
    ranked = gbc.least_used_first(pool, use_counts=counts)
    assert [x["_uses"] for x in ranked] == sorted(x["_uses"] for x in ranked)


def test_each_account_has_its_own_counts_and_unplayed_questions_come_first():
    pool = [q(i) for i in range(6)]
    for i in range(4):
        usage.record_use("host-a", f"Q{i:04d}")
    # Host A has played 0-3, so 4 and 5 (absent from the counts = 0) come first.
    assert {x["id"] for x in gbc.least_used_first(pool, "host-a")[:2]} == {"Q0004", "Q0005"}
    # Host B has played nothing: host A's plays do not touch B's order.
    assert usage.counts("host-b") == {}
    assert usage.count("host-a", "Q0000") == 1 and usage.count("host-a", "Q0005") == 0


def test_counts_survive_a_restart_and_a_game_without_a_host_uses_the_guest_counter():
    usage.record_use("host-a", "Q0001")
    usage.record_use("host-a", "Q0001")
    usage.record_use(None, "Q0002")
    usage.reset_cache()                                      # as after a restart: read from the store
    assert usage.counts("host-a") == {"Q0001": 2}
    assert usage.counts(None) == usage.counts(usage.GUEST) == {"Q0002": 1}


def test_the_just_played_question_goes_last_among_equals():
    pool = [q(i) for i in range(5)]
    for x in pool:
        usage.record_use("host-a", x["id"])
    usage.record_use("host-a", "Q0002")
    usage.record_use("host-a", "Q0003")
    usage.record_use("host-a", "Q0003")
    assert [x["id"] for x in gbc.least_used_first(pool, "host-a")][-2:] == ["Q0002", "Q0003"]


def test_consecutive_boards_differ_when_many_questions_are_equally_fresh():
    random.seed(7)
    questions = [q(i, points=p) for i, p in enumerate([100, 200, 300, 400, 500] * 8)]
    first, _, _ = gbc.build_standard_board(questions, None, 10, None)
    second, _, _ = gbc.build_standard_board(questions, None, 10, None)
    ids = lambda board: {x["id"] for items in board.values() for x in items}
    assert ids(first) != ids(second)


class FakeUploader:
    def __init__(self, questions):
        self.questions = {x["id"]: x for x in questions}


def test_hive_never_repeats_a_question_in_one_game():
    room = HexGameRoom("h1", "Test", "Blue", "Red", point_values=[100])
    room.grid = [{"id": i, "points": 100, "state": "neutral", "question": None, "asked": False} for i in range(25)]
    uploader = FakeUploader([q(i) for i in range(12)])
    seen = []
    for cell in range(12):                     # open 12 cells; each is answered wrong and reset
        res = room.select_cell(cell, uploader)
        seen.append(res["cell"]["question"]["id"])
    assert len(set(seen)) == 12                # twelve different questions
    # Pool exhausted: the game still gets a question rather than an empty cell.
    assert room.select_cell(12, uploader)["success"]
