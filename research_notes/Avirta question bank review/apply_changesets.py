"""Apply the reviewers' change-sets to contents/questions/*.json.

Usage:  python apply_changesets.py [--dry-run]

Re-runnable on a fresh checkout: edits and removals are matched by question id
(ids missing from the current files are skipped and logged), new questions get
ids from Q0002590 up (above every id ever used), and created_at of existing
questions is never touched. use_count is kept, except for the questions listed
in reset_use_count.json (replaced by a different question): those go to 0 and
are dropped from the usage ledgers in datastore/usage/. Files are written in the bank's own
format (json indent=2, ensure_ascii=False).
"""
import collections
import datetime
import glob
import json
import os
import re
import sys

SCRATCH = os.path.dirname(os.path.abspath(__file__))
REPO = r"C:/Users/shiha/OneDrive/Documents/PythonProjects/WebGames/Avirta/.claude/worktrees/question-database-review-491ce3"
NOTES = os.path.join(REPO, "research_notes", "Avirta question bank review")
QDIR = os.path.join(REPO, "contents", "questions")
sys.path.insert(0, REPO)
sys.path.insert(0, SCRATCH)
from contents.game_board_creator import build_standard_board  # noqa: E402
from questionmanagement.ai_engine.textnorm import DedupIndex  # noqa: E402
from validate_changeset import check_question, TYPES, POINTS, MIN_PER_CELL, MIN_TF_PER_LEVEL  # noqa: E402

FIRST_NEW_ID = 2590
BOARD_TYPE_SETS = {
    "all types": None,
    "multiple choice": ["multiple_choice"],
    "true/false": ["true_false"],
    "text": ["text"],
    "multiple choice + true/false": ["multiple_choice", "true_false"],
}


def load_bank():
    bank, trailing_nl = {}, {}
    for f in sorted(glob.glob(os.path.join(QDIR, "*.json"))):
        cat = os.path.splitext(os.path.basename(f))[0]
        rawb = open(f, "rb").read()
        raw = rawb.decode("utf-8").replace("\r\n", "\n")
        bank[cat] = json.loads(raw)
        trailing_nl[cat] = (raw.endswith("\n"), "\r\n" if b"\r\n" in rawb else "\n")
    return bank, trailing_nl


def stats(bank):
    out = {}
    for cat, qs in bank.items():
        out[cat] = {
            "total": len(qs),
            "types": dict(collections.Counter(q.get("type") for q in qs)),
            "tf_true": sum(1 for q in qs if q.get("type") == "true_false" and q.get("correct_answer") == "True"),
            "tf_false": sum(1 for q in qs if q.get("type") == "true_false" and q.get("correct_answer") == "False"),
            "points": {str(p): sum(1 for q in qs if q.get("points") == p) for p in POINTS},
        }
    return out


def main():
    dry = "--dry-run" in sys.argv
    bank, trailing_nl = load_bank()
    before = stats(bank)
    by_id = {}
    for cat, qs in bank.items():
        for q in qs:
            by_id[q["id"]] = (cat, q)
    max_id = max(int(re.sub(r"\D", "", i) or 0) for i in by_id)
    next_id = max(FIRST_NEW_ID, max_id + 1)
    now = datetime.datetime.now().replace(microsecond=0).isoformat()

    files = sorted(glob.glob(os.path.join(NOTES, "group_*_changes.json")),
                   key=lambda p: int(re.search(r"group_(\d+)_", p).group(1)))
    log = {"applied_at": now, "changesets": [os.path.basename(f) for f in files],
           "edited": [], "removed": [], "added": [], "skipped": []}
    to_remove = set()
    # Guard: refuse to run on files that already contain these changes.
    existing_texts = {q.get("question") for qs in bank.values() for q in qs}
    already = [a["question"] for f in files for a in json.load(open(f, encoding="utf-8")).get("add", [])
               if a["question"] in existing_texts]
    if already:
        print(f"ABORT: {len(already)} of the new questions are already in the bank, so these files already "
              f"contain the review. Start from fresh copies of the live question files. "
              f"First one: {already[0][:80]}")
        return 2
    for f in files:
        cs = json.load(open(f, encoding="utf-8"))
        group = re.search(r"group_(\d+)_", f).group(1)
        for e in cs.get("edit", []):
            eid = e["id"]
            if eid not in by_id:
                log["skipped"].append({"group": group, "id": eid, "why": "edit: id not in current bank"})
                continue
            cat, q = by_id[eid]
            fields = e["fields"]
            old = {k: q.get(k) for k in fields}
            old_question = q.get("question")
            for k, v in fields.items():
                q[k] = v
            if q.get("type") != "multiple_choice" and "options" in q and (q["options"] or "type" in fields):
                del q["options"]
            q["updated_at"] = now
            log["edited"].append({"group": group, "id": eid, "category": cat, "kind": e.get("kind"),
                                  "reason": e.get("reason"), "source": e.get("source"),
                                  "question_before": old_question, "before": old, "after": fields})
        for r in cs.get("remove", []):
            rid = r["id"]
            if rid not in by_id:
                log["skipped"].append({"group": group, "id": rid, "why": "remove: id not in current bank"})
                continue
            cat, q = by_id[rid]
            to_remove.add(rid)
            log["removed"].append({"group": group, "id": rid, "category": cat, "type": q.get("type"),
                                   "points": q.get("points"), "question": q.get("question"),
                                   "correct_answer": q.get("correct_answer"),
                                   "reason_code": r.get("reason_code"), "reason": r.get("reason")})
        for a in cs.get("add", []):
            cat = a["category_id"]
            if cat not in bank:
                log["skipped"].append({"group": group, "id": None, "why": f"add: unknown category {cat}"})
                continue
            new = {"type": a["type"], "question": a["question"]}
            if a["type"] == "multiple_choice":
                new["options"] = a["options"]
            new["correct_answer"] = a["correct_answer"]
            if a.get("acceptable_answers"):
                new["acceptable_answers"] = a["acceptable_answers"]
            new["explanation"] = a.get("explanation", "")
            new["points"] = a["points"]
            new["id"] = f"Q{next_id:07d}"
            next_id += 1
            new["category_id"] = cat
            new["created_at"] = now
            new["updated_at"] = now
            new["active"] = True
            new["use_count"] = 0
            src = str(a.get("source") or "")
            if src.startswith("http"):
                new["source_url"] = src
            bank[cat].append(new)
            log["added"].append({"group": group, "id": new["id"], "category": cat, "type": new["type"],
                                 "points": new["points"], "question": new["question"],
                                 "correct_answer": new["correct_answer"], "source": a.get("source")})

    for cat in bank:
        bank[cat] = [q for q in bank[cat] if q["id"] not in to_remove]

    # Questions replaced by a different question start again as never played:
    # use_count 0 in the file, and their tallies dropped from the usage ledgers
    # (effective plays = file use_count + sum over datastore/usage/*.json).
    reset_path = os.path.join(NOTES, "reset_use_count.json")
    reset_ids = set(json.load(open(reset_path, encoding="utf-8"))["ids"]) if os.path.isfile(reset_path) else set()
    log["use_count_reset"] = []
    for qid in sorted(reset_ids):
        if qid not in by_id or qid in to_remove:
            log["skipped"].append({"group": "reset", "id": qid, "why": "reset: id not in final bank"})
            continue
        q = by_id[qid][1]
        log["use_count_reset"].append({"id": qid, "use_count_before": q.get("use_count", 0)})
        q["use_count"] = 0
    ledger_edits = {}
    for path in sorted(glob.glob(os.path.join(REPO, "datastore", "usage", "*.json"))):
        rawb = open(path, "rb").read()
        counts = json.loads(rawb.decode("utf-8"))
        dropped = {k: v for k, v in counts.items() if k in reset_ids}
        if dropped:
            kept = {k: v for k, v in counts.items() if k not in reset_ids}
            eol = "\r\n" if b"\r\n" in rawb else "\n"
            ledger_edits[path] = (json.dumps(kept, ensure_ascii=False, sort_keys=True, indent=0), eol)
            log["use_count_reset"].append({"ledger": os.path.basename(path), "dropped": dropped})

    after = stats(bank)

    # ---- validate the whole resulting bank
    errors, warnings = [], []
    seen = set()
    for cat, qs in bank.items():
        for q in qs:
            if q["id"] in seen:
                errors.append(f"duplicate id {q['id']}")
            seen.add(q["id"])
            check_question(q, cat, f"{cat}/{q['id']}", errors, warnings)
        cells = collections.Counter((q.get("type"), q.get("points")) for q in qs)
        for t in TYPES:
            for p in POINTS:
                need = MIN_TF_PER_LEVEL if t == "true_false" else MIN_PER_CELL
                if cells[(t, p)] < need:
                    errors.append(f"{cat}: only {cells[(t, p)]} {t} at {p}")
        for label, types in BOARD_TYPE_SETS.items():
            for n in (5, 10):
                _, ok, _ = build_standard_board([dict(q) for q in qs], None, n, types)
                if not ok:
                    errors.append(f"{cat}: cannot build a {n}-question board with {label}")

    # near-duplicates among changed/new questions vs the rest of the bank
    touched = {x["id"] for x in log["added"]} | {x["id"] for x in log["edited"]}
    idx = DedupIndex()
    allq = [q for qs in bank.values() for q in qs]
    for q in allq:
        if q["id"] not in touched:
            idx.add(q)
    dups = []
    for q in allq:
        if q["id"] in touched:
            d = idx.find_duplicate(q, exclude_id=q["id"])
            if d:
                dups.append({"id": q["id"], "category": q["category_id"], "question": q["question"],
                             "matches": d[0].get("id"), "match_category": d[0].get("category_id"),
                             "match_question": d[0].get("question"), "score": d[1], "reason": d[2]})
            idx.add(q)
    log["possible_duplicates"] = dups
    log["stats_before"], log["stats_after"] = before, after

    # ---- report
    print(f"change-sets: {len(files)}  edited {len(log['edited'])}  removed {len(log['removed'])}  "
          f"added {len(log['added'])}  skipped {len(log['skipped'])}  possible duplicates {len(dups)}")
    tb = sum(v["total"] for v in before.values())
    ta = sum(v["total"] for v in after.values())
    print(f"questions: {tb} -> {ta}")
    tft = sum(v["tf_true"] for v in after.values())
    tff = sum(v["tf_false"] for v in after.values())
    print(f"true/false after: {tft} True / {tff} False")
    for cat in bank:
        b, a = before[cat], after[cat]
        print(f"  {cat:<28} {b['total']:>4} -> {a['total']:>4}   types {a['types']}  "
              f"tf T/F {a['tf_true']}/{a['tf_false']}  points {a['points']}")
    for s in log["skipped"]:
        print("SKIPPED:", s)
    for w in warnings[:40]:
        print("WARNING:", w)
    if len(warnings) > 40:
        print(f"... {len(warnings) - 40} more warnings")
    for d in dups[:60]:
        print(f"DUP? {d['id']} [{d['category']}] {d['question'][:60]}  ~  {d['matches']} [{d['match_category']}] "
              f"{str(d['match_question'])[:60]} ({d['reason']}, {d['score']})")
    for e in errors:
        print("ERROR:", e)
    print(f"{len(errors)} errors, {len(warnings)} warnings")

    if dry:
        print("dry run: nothing written")
        return 1 if errors else 0
    if errors:
        print("not writing: fix the errors first")
        return 1
    for cat, qs in bank.items():
        ends_nl, eol = trailing_nl[cat]
        out = json.dumps(qs, ensure_ascii=False, indent=2) + ("\n" if ends_nl else "")
        with open(os.path.join(QDIR, f"{cat}.json"), "w", encoding="utf-8", newline=eol) as fh:
            fh.write(out)
    for path, (text, eol) in ledger_edits.items():
        with open(path, "w", encoding="utf-8", newline=eol) as fh:
            fh.write(text)
    with open(os.path.join(NOTES, "applied_changes_log.json"), "w", encoding="utf-8") as fh:
        json.dump(log, fh, ensure_ascii=False, indent=1)
    print("written: contents/questions/*.json and applied_changes_log.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
