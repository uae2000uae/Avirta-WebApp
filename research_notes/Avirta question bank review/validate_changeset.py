"""Validate one reviewer's change-set for the Avirta question bank review.

Usage:  python validate_changeset.py <group_number>

Reads   scratchpad/inputs/group_<N>.json            (the questions under review)
and     <repo>/research_notes/Avirta question bank review/group_<N>_changes.json
Prints  errors (must fix), warnings (look at them) and the per-category table
        of question counts after the change-set is applied. Exit code 1 if any error.
"""
import collections
import glob
import json
import os
import re
import sys

REPO = r"C:/Users/shiha/OneDrive/Documents/PythonProjects/WebGames/Avirta/.claude/worktrees/question-database-review-491ce3"
SCRATCH = os.path.dirname(os.path.abspath(__file__))
NOTES = os.path.join(REPO, "research_notes", "Avirta question bank review")
sys.path.insert(0, REPO)
from questionmanagement.ai_engine.textnorm import DedupIndex  # noqa: E402

TYPES = ("multiple_choice", "true_false", "text")
POINTS = (100, 200, 300, 400, 500)
EDIT_FIELDS = {"question", "options", "correct_answer", "acceptable_answers", "explanation", "points", "type"}
REMOVE_CODES = {"too_easy", "wrong", "ambiguous", "bad_true_false", "duplicate", "time_sensitive",
                "too_obscure", "off_topic", "other"}
ENGLISH_CATS = {"cars", "quads_and_bikes", "superhero_movies", "jurassic_park"}
BANNED_OPTIONS = ("all of the above", "none of the above", "جميع ما سبق", "كل ما سبق", "لا شيء مما سبق",
                  "جميع الإجابات", "كل الإجابات", "لا شيء مما ذكر")
AR = re.compile(r"[\u0600-\u06FF]")

# Targets after the change-set (per category)
MIN_PER_CELL = 2          # every (type x points) cell
MIN_TF_PER_LEVEL = 2      # true_false at every points level (reviewers aimed for 3; 2 is enough to build every board)
MIN_ADDS = 15             # new questions per category
MIN_TF_ADDS = 6           # new true_false per category
MIN_FALSE_SHARE = 0.5     # share of new true_false whose answer is False


def check_question(q, cat, where, errors, warnings):
    t = q.get("type")
    if t not in TYPES:
        errors.append(f"{where}: type must be one of {TYPES}, got {t!r}")
        return
    if q.get("points") not in POINTS:
        errors.append(f"{where}: points must be one of {POINTS}, got {q.get('points')!r}")
    text = str(q.get("question") or "").strip()
    ans = q.get("correct_answer")
    if not text:
        errors.append(f"{where}: empty question")
    if not isinstance(ans, str) or not ans.strip():
        errors.append(f"{where}: correct_answer must be a non-empty string")
        return
    if cat in ENGLISH_CATS:
        if AR.search(text):
            errors.append(f"{where}: English category but question contains Arabic")
    elif not AR.search(text):
        errors.append(f"{where}: Arabic category but question has no Arabic")
    if t == "multiple_choice":
        opts = q.get("options")
        if not isinstance(opts, list) or len(opts) != 4 or len({str(o).strip() for o in opts}) != 4:
            errors.append(f"{where}: multiple_choice needs exactly 4 different options")
        elif ans not in opts:
            errors.append(f"{where}: correct_answer {ans!r} is not character-for-character one of the options")
        if isinstance(opts, list) and any(any(b in str(o).lower() for b in BANNED_OPTIONS) for o in opts):
            errors.append(f"{where}: 'all/none of the above' style option is not allowed")
    elif t == "true_false":
        if ans not in ("True", "False"):
            errors.append(f"{where}: true_false correct_answer must be exactly 'True' or 'False'")
        if text.endswith("?") or text.endswith("؟"):
            errors.append(f"{where}: true_false must be a statement, not a question (ends with ?)")
        if q.get("options"):
            errors.append(f"{where}: true_false must not have options")
    else:  # text
        if q.get("options"):
            errors.append(f"{where}: text question must not have options")
        if len(ans.split()) > 6:
            warnings.append(f"{where}: text answer is long ({len(ans.split())} words) - a host must judge it instantly")
        alts = q.get("acceptable_answers")
        if alts is not None and (not isinstance(alts, list) or not all(isinstance(a, str) for a in alts)):
            errors.append(f"{where}: acceptable_answers must be a list of strings")


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    g = sys.argv[1]
    group = json.load(open(os.path.join(SCRATCH, "inputs", f"group_{g}.json"), encoding="utf-8"))
    path = os.path.join(NOTES, f"group_{g}_changes.json")
    try:
        cs = json.load(open(path, encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: cannot read {path}: {exc}")
        sys.exit(1)

    errors, warnings = [], []
    for key in ("reviewed_ids", "edit", "remove", "add"):
        if not isinstance(cs.get(key), list):
            errors.append(f"top-level key {key!r} must be a list")
    if errors:
        print("\n".join("ERROR: " + e for e in errors))
        sys.exit(1)

    cats = group["categories"]
    existing = {}
    for cat, info in cats.items():
        for q in info["questions"]:
            existing[q["id"]] = (cat, dict(q))

    reviewed = set(cs["reviewed_ids"])
    missing = set(existing) - reviewed
    extra = reviewed - set(existing)
    if missing:
        errors.append(f"{len(missing)} ids not in reviewed_ids (every question must be reviewed): {sorted(missing)[:15]}")
    if extra:
        errors.append(f"reviewed_ids contains ids not in this group: {sorted(extra)[:15]}")

    removed = {}
    for r in cs["remove"]:
        rid = r.get("id")
        if rid not in existing:
            errors.append(f"remove: unknown id {rid!r}")
            continue
        if rid in removed:
            errors.append(f"remove: {rid} listed twice")
        if r.get("reason_code") not in REMOVE_CODES:
            errors.append(f"remove {rid}: reason_code must be one of {sorted(REMOVE_CODES)}")
        if not str(r.get("reason") or "").strip():
            errors.append(f"remove {rid}: reason is required")
        removed[rid] = r

    after = {qid: (cat, dict(q)) for qid, (cat, q) in existing.items() if qid not in removed}
    edited = set()
    for e in cs["edit"]:
        eid = e.get("id")
        if eid not in existing:
            errors.append(f"edit: unknown id {eid!r}")
            continue
        if eid in removed:
            errors.append(f"edit {eid}: also listed in remove - pick one")
            continue
        if eid in edited:
            errors.append(f"edit {eid}: listed twice - merge into one entry")
        edited.add(eid)
        fields = e.get("fields")
        if not isinstance(fields, dict) or not fields:
            errors.append(f"edit {eid}: 'fields' must be a non-empty object")
            continue
        bad = set(fields) - EDIT_FIELDS
        if bad:
            errors.append(f"edit {eid}: fields not allowed: {sorted(bad)} (allowed: {sorted(EDIT_FIELDS)})")
        if not str(e.get("reason") or "").strip():
            errors.append(f"edit {eid}: reason is required")
        cat, q = after[eid]
        q.update({k: v for k, v in fields.items() if k in EDIT_FIELDS})
        if q.get("type") != "multiple_choice":
            q.pop("options", None)
        same = all(existing[eid][1].get(k) == v for k, v in fields.items())
        if same:
            warnings.append(f"edit {eid}: no field actually changes")

    # every surviving question must now be valid
    for qid, (cat, q) in after.items():
        check_question(q, cat, f"{qid} ({'edited' if qid in edited else 'unchanged'})", errors, warnings)

    # duplicate index: whole bank except questions removed here
    idx = DedupIndex()
    for f in glob.glob(os.path.join(REPO, "contents", "questions", "*.json")):
        for q in json.load(open(f, encoding="utf-8")):
            if q["id"] in existing:
                continue
            idx.add(q)
    for qid, (cat, q) in after.items():
        idx.add({**q, "id": qid, "category_id": cat})

    adds_by_cat = collections.Counter()
    tf_adds = collections.Counter()
    tf_false = collections.Counter()
    for i, a in enumerate(cs["add"]):
        cat = a.get("category_id")
        where = f"add[{i}] ({cat}: {str(a.get('question'))[:50]})"
        if cat not in cats:
            errors.append(f"{where}: category_id must be one of {list(cats)}")
            continue
        unknown = set(a) - (EDIT_FIELDS | {"category_id", "source"})
        if unknown:
            errors.append(f"{where}: unknown keys {sorted(unknown)}")
        if a.get("type") == "multiple_choice" or a.get("options") is not None:
            pass
        check_question(a, cat, where, errors, warnings)
        if not str(a.get("explanation") or "").strip():
            errors.append(f"{where}: explanation is required for new questions")
        dup = idx.find_duplicate(a)
        if dup:
            ref, score, reason = dup
            errors.append(f"{where}: looks like a duplicate ({reason}, {score}) of {ref.get('id')} "
                          f"[{ref.get('category_id')}]: {str(ref.get('question'))[:70]}")
        idx.add({**a, "id": f"new{i}"})
        adds_by_cat[cat] += 1
        if a.get("type") == "true_false":
            tf_adds[cat] += 1
            tf_false[cat] += a.get("correct_answer") == "False"

    # per-category targets
    print("\nAFTER the change-set (rows = type, columns = points):")
    for cat in cats:
        cells = collections.Counter()
        for qid, (c, q) in after.items():
            if c == cat:
                cells[(q.get("type"), q.get("points"))] += 1
        for a in cs["add"]:
            if a.get("category_id") == cat:
                cells[(a.get("type"), a.get("points"))] += 1
        n_rem = sum(1 for rid in removed if existing[rid][0] == cat)
        n_edit = sum(1 for eid in edited if existing[eid][0] == cat)
        total = sum(cells.values())
        print(f"\n  {cat}: {cats[cat]['count']} before -> {total} after "
              f"(removed {n_rem}, edited {n_edit}, added {adds_by_cat[cat]}; new true_false {tf_adds[cat]}, "
              f"of which False {tf_false[cat]})")
        print("    " + " " * 16 + "".join(f"{p:>6}" for p in POINTS))
        for t in TYPES:
            print(f"    {t:<16}" + "".join(f"{cells[(t, p)]:>6}" for p in POINTS))
        for t in TYPES:
            for p in POINTS:
                need = MIN_TF_PER_LEVEL if t == "true_false" else MIN_PER_CELL
                if cells[(t, p)] < need:
                    errors.append(f"{cat}: only {cells[(t, p)]} {t} at {p} points after changes (need >= {need})")
        if adds_by_cat[cat] < MIN_ADDS:
            errors.append(f"{cat}: {adds_by_cat[cat]} new questions (need >= {MIN_ADDS})")
        if tf_adds[cat] < MIN_TF_ADDS:
            errors.append(f"{cat}: {tf_adds[cat]} new true_false (need >= {MIN_TF_ADDS})")
        elif tf_false[cat] < MIN_FALSE_SHARE * tf_adds[cat]:
            errors.append(f"{cat}: only {tf_false[cat]}/{tf_adds[cat]} new true_false are False (need at least half)")
        if n_rem > 0.4 * cats[cat]["count"]:
            warnings.append(f"{cat}: removing {n_rem} of {cats[cat]['count']} - double-check this is intended")

    print()
    for w in warnings:
        print("WARNING: " + w)
    for e in errors:
        print("ERROR: " + e)
    print(f"\n{len(errors)} errors, {len(warnings)} warnings. "
          f"reviewed {len(reviewed & set(existing))}/{len(existing)}, edits {len(edited)}, "
          f"removals {len(removed)}, additions {len(cs['add'])}")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
