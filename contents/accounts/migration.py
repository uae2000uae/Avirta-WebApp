"""One-time move of the old shared play counts into the admin account.

Before accounts existed, play counts were shared by everyone and stored in two
places: a ``use_count`` field on each question (and photo card) in the data
files, plus the per-server usage ledgers in ``datastore/usage/``. The true
count of a question was the sum of both.

``claim_legacy_usage`` adds those sums to one account, once. It runs the first
time the admin signs in, because the account id is only known then. A flag in
the account store makes sure it never runs twice.

``strip_use_counts`` then removes the ``use_count`` field from the data files.
The running server does this on its own live files (and syncs them to GitHub),
so no stale local copy is ever pushed over the online data. It is only called
after the counts are safely in the account store.
"""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone
from typing import Dict, Iterable, List, Optional

from contents.accounts import store, usage

log = logging.getLogger(__name__)

FLAG = "legacy_usage"


def _repo_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def data_dirs() -> List[str]:
    root = _repo_root()
    return [os.path.join(root, "contents", "questions"),
            os.path.join(root, "contents", "photo_cards", "cards")]


def ledger_dir() -> str:
    return os.path.join(_repo_root(), "datastore", "usage")


def _json_files(directory: str) -> List[str]:
    if not os.path.isdir(directory):
        return []
    return [os.path.join(directory, n) for n in sorted(os.listdir(directory)) if n.endswith(".json")]


def _load(path: str):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def legacy_totals(dirs: Optional[Iterable[str]] = None, ledgers: Optional[str] = None) -> Dict[str, int]:
    """{id: plays} = the count in the data files plus every usage ledger."""
    totals: Dict[str, int] = {}

    def add(item_id, value):
        try:
            n = int(value or 0)
        except (TypeError, ValueError):
            return
        if item_id and n > 0:
            totals[str(item_id)] = totals.get(str(item_id), 0) + n

    for directory in (data_dirs() if dirs is None else dirs):
        for path in _json_files(directory):
            rows = _load(path)
            for row in rows if isinstance(rows, list) else []:
                if isinstance(row, dict):
                    add(row.get("id"), row.get("use_count"))
    for path in _json_files(ledger_dir() if ledgers is None else ledgers):
        if not os.path.basename(path).startswith("usage_"):
            continue
        counts = _load(path)
        for item_id, value in (counts.items() if isinstance(counts, dict) else []):
            add(item_id, value)
    return totals


def claim_state() -> Optional[bool]:
    """True: the old counts were moved. False: they were not. None: cannot tell
    (the store did not answer), in which case nothing may be claimed or removed."""
    try:
        return bool(store.get_backend().get_system(FLAG).get("done"))
    except Exception as exc:
        log.error("LEGACY_USAGE_STATE_UNKNOWN %s", exc)
        return None


def is_claimed() -> bool:
    """True only when the store positively says the old counts were moved."""
    return claim_state() is True


_moved = {"yes": False, "checked": 0.0}


def counts_moved() -> bool:
    """Same as ``is_claimed`` but cheap to call often: once true it stays true,
    and a "not yet" is looked up again at most once a minute. Until it is true,
    saving a question keeps its old ``use_count`` in the file, so no count is
    dropped before the move."""
    if not _moved["yes"] and time.time() - _moved["checked"] > 60:
        _moved["checked"] = time.time()
        _moved["yes"] = is_claimed()
    return _moved["yes"]


def reset_cache() -> None:
    _moved.update(yes=False, checked=0.0)


def claim_legacy_usage(account_id: str, dirs: Optional[Iterable[str]] = None,
                       ledgers: Optional[str] = None) -> Optional[Dict[str, int]]:
    """Add the old shared counts to ``account_id``, once. Returns a summary, or
    None when it was already done or could not be done safely.

    The counts and the "done" flag are written together (one transaction in
    Firestore), so a failure half way can neither lose the counts nor add them
    twice. It refuses to run when the store would not survive a restart."""
    if not account_id or claim_state() is not False or not store.is_durable():
        return None
    totals = legacy_totals(dirs, ledgers)
    summary = {"questions": len(totals), "plays": sum(totals.values())}
    note = dict(summary, account_id=account_id,
                at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    try:
        if not store.get_backend().claim_usage_once(FLAG, account_id, totals, note):
            return None
    except Exception as exc:
        log.error("LEGACY_USAGE_CLAIM_FAILED %s", exc)
        return None
    usage.reset_cache()
    _moved.update(yes=True)
    log.info("LEGACY_USAGE_CLAIMED %s", summary)
    return summary


def strip_use_counts(dirs: Optional[Iterable[str]] = None) -> int:
    """Remove ``use_count`` from every question and photo card file. Returns the
    number of files rewritten. Runs only when the store positively says the
    counts were moved, and that store survives a restart."""
    if not is_claimed() or not store.is_durable():
        return 0
    changed = 0
    for directory in (data_dirs() if dirs is None else dirs):
        # Photo card files use indent 1, question files indent 2: keep each as it was.
        indent = 1 if os.path.basename(directory) == "cards" else 2
        for path in _json_files(directory):
            rows = _load(path)
            if not isinstance(rows, list) or not any(isinstance(r, dict) and "use_count" in r for r in rows):
                continue
            for row in rows:
                if isinstance(row, dict):
                    row.pop("use_count", None)
            tmp = f"{path}.tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(rows, fh, ensure_ascii=False, indent=indent)
                os.replace(tmp, path)
                changed += 1
            except OSError as exc:
                log.error("USE_COUNT_STRIP_FAILED %s: %s", path, exc)
    return changed
