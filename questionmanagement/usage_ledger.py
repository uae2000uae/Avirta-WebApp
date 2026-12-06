"""The old shared usage ledgers (read-only history).

Play counts used to be shared by everyone and kept in one file per server:

    datastore/usage/usage_<INSTANCE_ID>.json   ->   { "Q0001331": 12, ... }

Counts now belong to accounts (contents/accounts/usage.py) and nothing writes
these files any more. They are only read once, when the old counts are moved
into the admin account (contents/accounts/migration.py), and merged when a
pull from GitHub brings one in.

    get_totals()              -> {question_id: total across all ledgers}
    merge_ledger_file(...)    -> merge a ledger downloaded from GitHub
"""
from __future__ import annotations

import json
import os
import threading
import uuid
from typing import Dict, List, Optional

_LOCK = threading.RLock()
_USAGE_SUBDIR = ("datastore", "usage")


def _repo_root() -> str:
    # questionmanagement/usage_ledger.py -> repo root is one level up
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def usage_dir() -> str:
    d = os.path.join(_repo_root(), *_USAGE_SUBDIR)
    os.makedirs(d, exist_ok=True)
    return d


_INSTANCE_ID: Optional[str] = None


def instance_id() -> str:
    """Stable id for this container/process.

    Persisted in datastore/usage/.instance_id so a process restart within the
    same container reuses the same ledger file. A brand-new container (e.g. a new
    Cloud Run revision) gets a fresh id; totals still sum correctly across files.
    """
    global _INSTANCE_ID
    if _INSTANCE_ID:
        return _INSTANCE_ID
    with _LOCK:
        if _INSTANCE_ID:
            return _INSTANCE_ID
        marker = os.path.join(usage_dir(), ".instance_id")
        try:
            if os.path.isfile(marker):
                with open(marker, "r", encoding="utf-8") as fh:
                    val = fh.read().strip()
                if val:
                    _INSTANCE_ID = val
                    return _INSTANCE_ID
        except Exception:
            pass
        rev = os.environ.get("K_REVISION") or "local"
        _INSTANCE_ID = f"{rev}_{uuid.uuid4().hex[:8]}"
        try:
            with open(marker, "w", encoding="utf-8") as fh:
                fh.write(_INSTANCE_ID)
        except Exception:
            pass
        return _INSTANCE_ID


def _ledger_filename(inst: Optional[str] = None) -> str:
    return f"usage_{inst or instance_id()}.json"


def this_ledger_path() -> str:
    return os.path.join(usage_dir(), _ledger_filename())


def this_ledger_relpath() -> str:
    """Repo-relative path of this instance's ledger (for the GitHub push)."""
    return f"{_USAGE_SUBDIR[0]}/{_USAGE_SUBDIR[1]}/{_ledger_filename()}"


# In-memory copy of THIS instance's ledger (disk is kept in sync on every write).
_ledger: Optional[Dict[str, int]] = None


def _load_this_ledger() -> Dict[str, int]:
    global _ledger
    if _ledger is not None:
        return _ledger
    data: Dict[str, int] = {}
    path = this_ledger_path()
    if os.path.isfile(path):
        try:
            with open(path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            if isinstance(raw, dict):
                data = {str(k): int(v) for k, v in raw.items()
                        if isinstance(v, (int, float))}
        except Exception:
            data = {}
    _ledger = data
    return _ledger


def _save_this_ledger() -> None:
    path = this_ledger_path()
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(_ledger or {}, fh, ensure_ascii=False, sort_keys=True, indent=0)
    os.replace(tmp, path)  # atomic


def list_ledger_files(directory: Optional[str] = None) -> List[str]:
    d = directory or usage_dir()
    out: List[str] = []
    if os.path.isdir(d):
        for name in sorted(os.listdir(d)):
            if name.startswith("usage_") and name.endswith(".json"):
                out.append(os.path.join(d, name))
    return out


def _parse_counts(raw: object) -> Dict[str, int]:
    out: Dict[str, int] = {}
    if isinstance(raw, dict):
        for k, v in raw.items():
            try:
                out[str(k)] = int(v)
            except (TypeError, ValueError):
                continue
    return out


def merge_ledger_file(filename: str, remote_data: bytes,
                      directory: Optional[str] = None) -> bytes:
    """Merge a ledger downloaded from GitHub into the local copy of the same file.

    Ledgers only grow, so the correct merge keeps the larger count of each
    question. Returns the merged file contents as written to disk.
    """
    global _ledger
    try:
        remote = _parse_counts(json.loads(remote_data.decode("utf-8")))
    except (ValueError, UnicodeDecodeError):
        remote = {}
    d = directory or usage_dir()
    path = os.path.join(d, os.path.basename(filename))
    with _LOCK:
        # This server's own ledger is also held in memory: merge there too.
        # (Before the first play there is no in-memory copy, so the disk is enough.)
        own = bool(_INSTANCE_ID) and os.path.abspath(path) == os.path.abspath(
            os.path.join(usage_dir(), _ledger_filename()))
        if own:
            local = dict(_load_this_ledger())
        else:
            local = {}
            if os.path.isfile(path):
                try:
                    with open(path, "r", encoding="utf-8") as fh:
                        local = _parse_counts(json.load(fh))
                except (OSError, ValueError):
                    local = {}
        merged = dict(local)
        for qid, n in remote.items():
            if n > merged.get(qid, 0):
                merged[qid] = n
        if own:
            _ledger = merged
            _save_this_ledger()
        else:
            os.makedirs(d, exist_ok=True)
            tmp = f"{path}.tmp"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(merged, fh, ensure_ascii=False, sort_keys=True, indent=0)
            os.replace(tmp, path)
        with open(path, "rb") as fh:
            return fh.read()


def get_totals() -> Dict[str, int]:
    """Sum usage across ALL ledger files -> {question_id: total_uses}."""
    totals: Dict[str, int] = {}
    with _LOCK:
        for path in list_ledger_files():
            try:
                with open(path, "r", encoding="utf-8") as fh:
                    raw = json.load(fh)
            except Exception:
                continue
            if not isinstance(raw, dict):
                continue
            for qid, v in raw.items():
                try:
                    totals[str(qid)] = totals.get(str(qid), 0) + int(v)
                except (TypeError, ValueError):
                    continue
    return totals
