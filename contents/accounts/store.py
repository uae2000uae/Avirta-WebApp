"""Where account data lives.

Each account has two documents, both keyed by the account id (Google's stable
user id, ``sub``):

    profile   who they are and everything that is not a counter:
                email, name, picture, role, created_at, last_login_at,
                login_count, games_hosted, games_by_type, last_game_at,
                reports (the questions they reported), settings (preferences
                opened to users later) and game_settings (their own game
                defaults, when those are opened to users).
    usage     {"counts": {question_id: plays}}. A question that is not listed
              has never been played by this account, so it counts as 0.

There is also a small ``system`` area for one-off flags (see migration.py),
and ``requests``: what users ask the admin for (a new category, more questions),
one record per request, keyed by its id (see user_requests.py).

On Cloud Run (``ACCOUNT_STORE=firestore``) this is Firestore, in the same
database as the live game rooms; the data is private and survives deploys.
Anywhere else it is JSON files in ``ACCOUNTS_DIR`` (default
``datastore/accounts``), which is never committed or deployed.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)

_SAFE_ID = re.compile(r"[^A-Za-z0-9_.-]")


def _repo_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def default_dir() -> str:
    return os.environ.get("ACCOUNTS_DIR") or os.path.join(_repo_root(), "datastore", "accounts")


class JsonAccountBackend:
    """One folder of JSON files: ``<id>.profile.json``, ``<id>.usage.json``, ``_system.json``."""

    def __init__(self, directory: Optional[str] = None):
        self.directory = directory or default_dir()
        self._lock = threading.RLock()

    def _path(self, account_id: str, kind: str) -> str:
        return os.path.join(self.directory, f"{_SAFE_ID.sub('_', str(account_id))}.{kind}.json")

    def _read(self, path: str) -> Dict[str, Any]:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _write(self, path: str, data: Dict[str, Any]) -> None:
        os.makedirs(self.directory, exist_ok=True)
        tmp = f"{path}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1, sort_keys=True)
        os.replace(tmp, path)

    def get_profile(self, account_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            return self._read(self._path(account_id, "profile")) or None

    def merge_profile(self, account_id: str, fields: Dict[str, Any]) -> None:
        with self._lock:
            path = self._path(account_id, "profile")
            data = self._read(path)
            data.update(fields)
            self._write(path, data)

    def replace_profile_field(self, account_id: str, name: str, value: Any) -> None:
        """Set one field of the profile to exactly ``value`` (nothing of the old value is kept)."""
        self.merge_profile(account_id, {name: value})

    def list_profiles(self) -> List[Dict[str, Any]]:
        with self._lock:
            if not os.path.isdir(self.directory):
                return []
            names = sorted(n for n in os.listdir(self.directory) if n.endswith(".profile.json"))
            return [p for p in (self._read(os.path.join(self.directory, n)) for n in names) if p]

    def get_usage(self, account_id: str) -> Dict[str, int]:
        with self._lock:
            return _clean_counts(self._read(self._path(account_id, "usage")).get("counts"))

    def add_usage(self, account_id: str, deltas: Dict[str, int]) -> None:
        with self._lock:
            path = self._path(account_id, "usage")
            counts = _clean_counts(self._read(path).get("counts"))
            for question_id, n in deltas.items():
                counts[question_id] = counts.get(question_id, 0) + int(n)
            self._write(path, {"counts": counts})

    def claim_usage_once(self, flag: str, account_id: str, totals: Dict[str, int],
                         note: Dict[str, Any]) -> bool:
        """Add ``totals`` to the account and set the flag, as one step. False if
        the flag was already set (nothing is added then)."""
        with self._lock:
            if self.get_system(flag).get("done"):
                return False
            self.add_usage(account_id, totals)
            self.set_system(flag, dict(note, done=True))
            return True

    def get_system(self, name: str) -> Dict[str, Any]:
        with self._lock:
            value = self._read(os.path.join(self.directory, "_system.json")).get(name)
            return value if isinstance(value, dict) else {}

    def set_system(self, name: str, data: Dict[str, Any]) -> None:
        with self._lock:
            path = os.path.join(self.directory, "_system.json")
            everything = self._read(path)
            everything[name] = data
            self._write(path, everything)

    def _requests_path(self) -> str:
        return os.path.join(self.directory, "_requests.json")

    def add_request(self, record: Dict[str, Any]) -> None:
        with self._lock:
            everything = self._read(self._requests_path())
            everything[record["id"]] = record
            self._write(self._requests_path(), everything)

    def get_request(self, request_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            found = self._read(self._requests_path()).get(request_id)
            return dict(found) if isinstance(found, dict) else None

    def list_requests(self, account_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._lock:
            rows = [r for r in self._read(self._requests_path()).values() if isinstance(r, dict)]
        return [dict(r) for r in rows if account_id is None or r.get("account_id") == account_id]

    def update_request(self, request_id: str, fields: Dict[str, Any]) -> bool:
        with self._lock:
            everything = self._read(self._requests_path())
            if not isinstance(everything.get(request_id), dict):
                return False
            everything[request_id].update(fields)
            self._write(self._requests_path(), everything)
            return True


class FirestoreAccountBackend:
    """accounts/{id}, account_usage/{id} and account_system/{name} in a named database."""

    def __init__(self, database: str):
        from google.cloud import firestore  # imported lazily; only needed on Cloud Run
        self._fs = firestore
        client = self._client = firestore.Client(database=database)
        self._profiles = client.collection("accounts")
        self._usage = client.collection("account_usage")
        self._system = client.collection("account_system")
        self._requests = client.collection("account_requests")

    def get_profile(self, account_id: str) -> Optional[Dict[str, Any]]:
        snap = self._profiles.document(account_id).get()
        return snap.to_dict() if snap.exists else None

    def merge_profile(self, account_id: str, fields: Dict[str, Any]) -> None:
        self._profiles.document(account_id).set(fields, merge=True)

    def replace_profile_field(self, account_id: str, name: str, value: Any) -> None:
        """Set one field of the profile to exactly ``value``. (A merge would keep
        keys of an old map that the new one no longer has.)"""
        ref = self._profiles.document(account_id)
        try:
            ref.update({name: value})
        except Exception:
            ref.set({name: value}, merge=True)      # no profile document yet

    def list_profiles(self) -> List[Dict[str, Any]]:
        return [snap.to_dict() for snap in self._profiles.stream()]

    def get_usage(self, account_id: str) -> Dict[str, int]:
        snap = self._usage.document(account_id).get()
        return _clean_counts((snap.to_dict() or {}).get("counts")) if snap.exists else {}

    def add_usage(self, account_id: str, deltas: Dict[str, int]) -> None:
        items = list(deltas.items())
        # Increment is atomic on the server, so no play is lost. Large batches
        # (the one-time migration) go in slices to stay well inside write limits.
        for start in range(0, len(items), 400):
            part = {qid: self._fs.Increment(int(n)) for qid, n in items[start:start + 400]}
            self._usage.document(account_id).set({"counts": part}, merge=True)

    def claim_usage_once(self, flag: str, account_id: str, totals: Dict[str, int],
                         note: Dict[str, Any]) -> bool:
        """Add ``totals`` to the account and set the flag in ONE transaction, so
        a failure can never leave the counts added without the flag (which would
        add them again on the next try). False if the flag was already set."""
        flag_ref = self._system.document(flag)
        usage_ref = self._usage.document(account_id)

        @self._fs.transactional
        def run(transaction):
            done = flag_ref.get(transaction=transaction)
            if done.exists and (done.to_dict() or {}).get("done"):
                return False
            snap = usage_ref.get(transaction=transaction)
            counts = _clean_counts((snap.to_dict() or {}).get("counts")) if snap.exists else {}
            for question_id, n in totals.items():
                counts[question_id] = counts.get(question_id, 0) + int(n)
            transaction.set(usage_ref, {"counts": counts})
            transaction.set(flag_ref, dict(note, done=True))
            return True

        return bool(run(self._client.transaction()))

    def get_system(self, name: str) -> Dict[str, Any]:
        snap = self._system.document(name).get()
        return (snap.to_dict() or {}) if snap.exists else {}

    def set_system(self, name: str, data: Dict[str, Any]) -> None:
        self._system.document(name).set(data)

    def add_request(self, record: Dict[str, Any]) -> None:
        self._requests.document(record["id"]).set(record)

    def get_request(self, request_id: str) -> Optional[Dict[str, Any]]:
        snap = self._requests.document(request_id).get()
        return snap.to_dict() if snap.exists else None

    def list_requests(self, account_id: Optional[str] = None) -> List[Dict[str, Any]]:
        query = self._requests
        if account_id is not None:
            query = query.where("account_id", "==", account_id)
        return [snap.to_dict() for snap in query.stream()]

    def update_request(self, request_id: str, fields: Dict[str, Any]) -> bool:
        ref = self._requests.document(request_id)
        if not ref.get().exists:
            return False
        ref.update(fields)
        return True


def _clean_counts(raw: Any) -> Dict[str, int]:
    out: Dict[str, int] = {}
    if isinstance(raw, dict):
        for key, value in raw.items():
            try:
                out[str(key)] = int(value)
            except (TypeError, ValueError):
                continue
    return out


_backend = None
_backend_lock = threading.Lock()


def get_backend():
    """The shared backend for this process."""
    global _backend
    if _backend is None:
        with _backend_lock:
            if _backend is None:
                _backend = _backend_from_env()
    return _backend


def is_durable() -> bool:
    """True when what is written here will still be there after a restart. On
    Cloud Run only Firestore is: local files there vanish with the instance."""
    if not os.environ.get("K_SERVICE"):
        return True
    return isinstance(get_backend(), FirestoreAccountBackend)


def set_backend(backend) -> None:
    """Replace the backend (tests)."""
    global _backend
    _backend = backend


def _backend_from_env():
    if os.environ.get("ACCOUNT_STORE", "").lower() == "firestore":
        try:
            return FirestoreAccountBackend(os.environ.get("FIRESTORE_DATABASE", "avirta-state"))
        except Exception as exc:  # pragma: no cover - depends on the environment
            log.error("ACCOUNT_STORE_UNAVAILABLE falling back to local files: %s", exc)
    return JsonAccountBackend()
