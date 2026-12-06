"""Each account's question play counts.

A play is counted against the account that hosts the game, the moment the
question is used. Nothing is created in advance: a question that an account has
never played is simply absent from its counts and reads as 0, so it is always
among the least used.

Counts are kept in memory per account and written through to the account store
on every play. If a write fails, the plays stay in memory and go out with the
next successful write.
"""
from __future__ import annotations

import logging
import random
import threading
from typing import Dict, Iterable, List, Optional

from contents.accounts import store

log = logging.getLogger(__name__)

# Games with no signed-in host (sign-in not set up, or a room made before it was).
GUEST = "guest"

_lock = threading.RLock()
_counts: Dict[str, Dict[str, int]] = {}
_unsaved: Dict[str, Dict[str, int]] = {}
# Order in which each account played questions (oldest first). Among equally
# used questions, the ones just played go last.
_recent: Dict[str, Dict[str, None]] = {}
_RECENT_MAX = 3000


def _key(account_id: Optional[str]) -> str:
    return str(account_id) if account_id else GUEST


def counts(account_id: Optional[str]) -> Dict[str, int]:
    """{question_id: plays} for the account. Read it; do not change it."""
    key = _key(account_id)
    with _lock:
        if key not in _counts:
            try:
                _counts[key] = store.get_backend().get_usage(key)
            except Exception as exc:
                log.error("ACCOUNT_USAGE_LOAD_FAILED %s: %s", key, exc)
                return {}
        return _counts[key]


def count(account_id: Optional[str], question_id: str) -> int:
    return int(counts(account_id).get(question_id, 0))


def record_use(account_id: Optional[str], question_id: str, n: int = 1) -> int:
    """Count ``n`` plays of a question for the account. Returns its new count."""
    if not question_id:
        return 0
    key = _key(account_id)
    with _lock:
        mine = counts(key)
        mine[question_id] = int(mine.get(question_id, 0)) + int(n)
        _counts.setdefault(key, mine)
        recent = _recent.setdefault(key, {})
        recent.pop(question_id, None)
        recent[question_id] = None
        while len(recent) > _RECENT_MAX:
            recent.pop(next(iter(recent)))
        waiting = _unsaved.setdefault(key, {})
        waiting[question_id] = waiting.get(question_id, 0) + int(n)
        try:
            store.get_backend().add_usage(key, dict(waiting))
            waiting.clear()
        except Exception as exc:
            log.error("ACCOUNT_USAGE_SAVE_FAILED %s (kept in memory, will retry): %s", key, exc)
        return mine[question_id]


def add_many(account_id: Optional[str], deltas: Dict[str, int]) -> None:
    """Add a whole set of counts at once (the one-time migration). Raises on failure."""
    key = _key(account_id)
    deltas = {qid: int(n) for qid, n in deltas.items() if qid and int(n) > 0}
    if not deltas:
        return
    with _lock:
        store.get_backend().add_usage(key, deltas)
        _counts.pop(key, None)  # read the stored result back on next use


def recently_played(account_id: Optional[str]) -> Dict[str, int]:
    """{question_id: rank}; a higher rank was played more recently."""
    with _lock:
        return {qid: i for i, qid in enumerate(_recent.get(_key(account_id), {}))}


def least_used_first(questions: Iterable[dict], account_id: Optional[str] = None,
                     use_counts: Optional[Dict[str, int]] = None) -> List[dict]:
    """Least-used questions first for this account. Among questions with the same
    count, ones played most recently go last and the rest come in random order,
    so boards do not repeat the same questions game after game.

    ``use_counts`` replaces the account's counts (pass ``{}`` to ignore usage)."""
    if use_counts is None:
        use_counts = counts(account_id)
        recent = recently_played(account_id)
    else:
        recent = {}
    shuffled = list(questions)
    random.shuffle(shuffled)
    return sorted(shuffled, key=lambda q: (int(use_counts.get(q.get("id"), 0) or 0),
                                           recent.get(q.get("id"), -1)))


def reset_cache() -> None:
    """Forget everything held in memory (tests, or after the store was replaced)."""
    with _lock:
        _counts.clear()
        _unsaved.clear()
        _recent.clear()
