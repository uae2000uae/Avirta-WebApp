"""Private app data lives in Google Cloud, not on GitHub.

GitHub keeps only what the site needs to load for everyone: the questions,
the category tags and the photo cards. Everything else the app writes while it
runs is private admin data and is kept in Firestore (collection
``admin_files``, in the same database as the accounts and the live rooms),
one document per file:

    LIVE     files the app reads back: reported questions, AI batches, the
             saved AI presets and the old game settings file. They are put
             back on disk when the server starts, and a file the app deletes
             is deleted in the store too.
    ARCHIVE  files nobody reads back: the game logs and room snapshots. They
             are only ever added. Read them in the Firestore console.

The code that reads and writes these files is unchanged: it still uses the
files on disk. This module copies them to the store on the same triggers as
the GitHub sync (github_sync.py calls ``capture`` and ``flush``), and
``startup`` brings the LIVE files back before the app reads them. A Cloud Run
disk is empty after every restart, so the store is the only lasting copy.

Switch: ``PRIVATE_STORE=firestore`` (set in cloudbuild.yaml). Without it this
module does nothing and the files on disk are the data, as on a developer's
computer and in the tests.

The first start with the switch on copies the files shipped with the deploy
into the store ("seeding") and records that it did. From then on the store
wins over any copy that comes with a deploy.

Safety rules, each of which exists because breaking it loses data:
  * nothing LIVE is uploaded or deleted until the LIVE files were restored in
    this process (otherwise one saved preset would replace all of them, and an
    empty folder would read as "everything was deleted");
  * if the restore at startup fails, later attempts only add what is missing
    here and only upload files this process itself wrote;
  * the "seeded" mark is set only after every file was stored.
"""
from __future__ import annotations

import fnmatch
import glob
import hashlib
import logging
import os
import tempfile
import threading
import time
from typing import Dict, List, Optional, Tuple

log = logging.getLogger("avirta.private_store")

LIVE_GLOBS = [
    "questionmanagement/reported_questions/*.json",
    "questionmanagement/ai_generated_questions/*.json",
    "contents/admin_controls/saved_api_settings.json",
    "contents/admin_controls/game_settings.json",
]
ARCHIVE_GLOBS = [
    "contents/game_events/*.json",
    "contents/game_events/events/*.jsonl",
    "contents/game_events/rooms/*.json",
]
PRIVATE_GLOBS = LIVE_GLOBS + ARCHIVE_GLOBS
NEVER_STORE = {".local_ai_keys.json"}

MAX_FILE_BYTES = 900_000        # a Firestore document holds at most 1 MiB
SEED_FLAG = "seeded"
TIMEOUT = 30                    # seconds for one call to the store


def _repo_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _sha(data: bytes) -> str:
    return hashlib.sha1(data).hexdigest()


def group_of(rel: str) -> Optional[str]:
    if os.path.basename(rel) in NEVER_STORE:
        return None
    if any(fnmatch.fnmatch(rel, pattern) for pattern in LIVE_GLOBS):
        return "live"
    if any(fnmatch.fnmatch(rel, pattern) for pattern in ARCHIVE_GLOBS):
        return "archive"
    return None


def is_private(rel: str) -> bool:
    return group_of(rel) is not None


# ------------------------------------------------------------------- backends
class FirestoreFiles:
    """admin_files/{path with ~ for /}: path, group, sha, size, updated_at, data."""

    def __init__(self, database: str):
        from google.cloud import firestore  # only needed on Cloud Run
        self._fs = firestore
        self._client = firestore.Client(database=database)
        self._files = self._client.collection("admin_files")
        self._meta = self._client.collection("admin_files_meta")

    @staticmethod
    def _key(rel: str) -> str:
        return rel.replace("/", "~")

    def live_files(self) -> Dict[str, Tuple[str, bytes]]:
        """{path: (sha, content)} of every LIVE file."""
        out = {}
        for snap in self._files.where("group", "==", "live").stream(timeout=TIMEOUT):
            doc = snap.to_dict() or {}
            if doc.get("path"):
                out[doc["path"]] = (doc.get("sha") or "", bytes(doc.get("data") or b""))
        return out

    def put_many(self, files: Dict[str, bytes]) -> None:
        batch, size, count = self._client.batch(), 0, 0
        for rel, data in files.items():
            if count and (count >= 200 or size + len(data) > 4_000_000):
                batch.commit(timeout=TIMEOUT)
                batch, size, count = self._client.batch(), 0, 0
            batch.set(self._files.document(self._key(rel)), {
                "path": rel, "group": group_of(rel), "sha": _sha(data), "size": len(data),
                "updated_at": self._fs.SERVER_TIMESTAMP, "data": data})
            size, count = size + len(data), count + 1
        if count:
            batch.commit(timeout=TIMEOUT)

    def delete(self, rel: str) -> None:
        self._files.document(self._key(rel)).delete(timeout=TIMEOUT)

    def get_flag(self, name: str) -> Dict[str, object]:
        snap = self._meta.document(name).get(timeout=TIMEOUT)
        return (snap.to_dict() or {}) if snap.exists else {}

    def set_flag(self, name: str, data: Dict[str, object]) -> None:
        self._meta.document(name).set(data, timeout=TIMEOUT)


class MemoryFiles:
    """The same store in memory (tests)."""

    def __init__(self):
        self.files: Dict[str, bytes] = {}
        self.flags: Dict[str, Dict[str, object]] = {}

    def live_files(self) -> Dict[str, Tuple[str, bytes]]:
        return {rel: (_sha(data), data) for rel, data in self.files.items() if group_of(rel) == "live"}

    def put_many(self, files: Dict[str, bytes]) -> None:
        self.files.update(files)

    def delete(self, rel: str) -> None:
        self.files.pop(rel, None)

    def get_flag(self, name: str) -> Dict[str, object]:
        return dict(self.flags.get(name) or {})

    def set_flag(self, name: str, data: Dict[str, object]) -> None:
        self.flags[name] = dict(data)


# ---------------------------------------------------------------------- state
_lock = threading.RLock()         # the dictionaries below (never held during a store call)
_io_lock = threading.RLock()      # one startup or flush at a time
_backend = None
_backend_set = False              # a backend was given by set_backend (tests)
_backend_tried_at = 0.0
_started_at = time.time()         # when this server's disk started empty (see _boot_marker)
_ready = False                    # the LIVE files were brought back in this process
_full_restore = False             # ... at the container's first start, before anything was written
_known: Dict[str, str] = {}       # path -> sha of the copy the store holds
_live_here: set = set()           # LIVE paths that exist both here and in the store
_pending: Dict[str, bytes] = {}   # contents captured for the next flush
_sha_cache: Dict[str, Tuple[int, int, str]] = {}


def set_backend(backend) -> None:
    """Replace the backend and forget everything, as a new process would (tests)."""
    global _backend, _backend_set, _ready, _full_restore, _started_at
    with _lock:
        _backend, _backend_set = backend, True
        _ready = _full_restore = False
        _started_at = time.time()
        _known.clear()
        _live_here.clear()
        _pending.clear()
        _sha_cache.clear()


def wanted() -> bool:
    """The private store is switched on for this server."""
    return _backend is not None or (not _backend_set and os.environ.get("PRIVATE_STORE", "").lower() == "firestore")


def get_backend():
    """The store, or None. When it is switched on but could not be opened,
    this tries again (at most every 30 seconds): "could not open" must never
    be mistaken for "switched off", or private data would silently go nowhere."""
    global _backend, _backend_tried_at
    with _lock:
        if _backend is None and not _backend_set and wanted() and time.time() - _backend_tried_at > 30:
            _backend_tried_at = time.time()
            try:
                _backend = FirestoreFiles(os.environ.get("FIRESTORE_DATABASE", "avirta-state"))
            except Exception as exc:
                log.error("PRIVATE_STORE_UNAVAILABLE %s", exc)
        return _backend


def enabled() -> bool:
    return wanted()


UNAVAILABLE = "The private store in Google Cloud could not be opened."


def _boot_marker(root: str) -> str:
    """A file in the temp folder that says this server's disk has already been
    restored once. The server may start a new worker process inside the same
    container (after a crash or a timeout): that process must not treat files
    the previous one wrote as stale copies from the deploy."""
    name = "avirta-private-store-" + hashlib.sha1(os.path.abspath(root).encode("utf-8")).hexdigest()[:12]
    return os.path.join(tempfile.gettempdir(), name)


# ---------------------------------------------------------------------- files
def _abs(root: str, rel: str) -> str:
    return os.path.join(root, *rel.split("/"))


def list_private_files(root: Optional[str] = None, globs: Optional[List[str]] = None) -> List[str]:
    root = root or _repo_root()
    out = set()
    for pattern in (PRIVATE_GLOBS if globs is None else globs):
        for path in glob.glob(_abs(root, pattern)):
            if os.path.isfile(path) and os.path.basename(path) not in NEVER_STORE:
                out.add(os.path.relpath(path, root).replace("\\", "/"))
    return sorted(out)


def _file_sha(path: str) -> str:
    stat = os.stat(path)
    cached = _sha_cache.get(path)
    if cached and cached[0] == stat.st_size and cached[1] == stat.st_mtime_ns:
        return cached[2]
    with open(path, "rb") as fh:
        sha = _sha(fh.read())
    _sha_cache[path] = (stat.st_size, stat.st_mtime_ns, sha)
    return sha


def _write(root: str, rel: str, data: bytes) -> None:
    path = _abs(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, path)


def _changed(root: str) -> Dict[str, bytes]:
    """The private files this process must send: different from the store's
    copy and, unless the files were fully restored at startup, written by this
    process (a copy shipped with a deploy may be older than the store's)."""
    out: Dict[str, bytes] = {}
    for rel in list_private_files(root):
        path = _abs(root, rel)
        try:
            written_here = os.path.getmtime(path) >= _started_at
            if group_of(rel) == "live":
                if not _ready or (not _full_restore and not written_here):
                    continue
            elif not written_here:
                continue                         # archives: only what this process wrote
            if _known.get(rel) == _file_sha(path):
                continue
            with open(path, "rb") as fh:
                out[rel] = fh.read()
        except OSError:
            continue
    return out


# -------------------------------------------------------------------- startup
def startup(root: Optional[str] = None, at_boot: bool = False) -> Tuple[bool, str]:
    """Bring the LIVE files back (and seed the store the first time). Never raises.

    ``at_boot=True`` is for the one call app.py makes before the app reads or
    writes any of these files. Only the first such call in a container may
    replace or remove copies here (they came with the deploy). Any later call,
    a retry after a failure or a new worker process in the same container,
    only adds what is missing here: files written since must survive."""
    global _ready, _full_restore, _started_at
    if not wanted():
        return True, "Private store is off: the files on disk are the data."
    root = root or _repo_root()
    with _io_lock:
        if _ready:
            return True, "Already restored."
        first_boot = False
        if at_boot:
            marker = _boot_marker(root)
            try:
                _started_at = os.path.getmtime(marker)      # an earlier process already started here
            except OSError:
                first_boot = True
                try:
                    with open(marker, "w", encoding="utf-8") as fh:
                        fh.write("restored")
                    _started_at = os.path.getmtime(marker)
                except OSError as exc:
                    log.error("PRIVATE_STORE_MARKER_FAILED %s", exc)
        backend = get_backend()
        if backend is None:
            return False, UNAVAILABLE
        try:
            seeded = bool(backend.get_flag(SEED_FLAG).get("done"))
            stored = backend.live_files()
        except Exception as exc:
            log.error("PRIVATE_STORE_RESTORE_FAILED %s", exc)
            return False, f"Could not read the private store ({type(exc).__name__})."

        if not seeded:
            # Nothing was ever stored: the files on this disk are the only copy
            # (they came with the deploy, plus anything written since).
            files, too_big = {}, []
            for rel in list_private_files(root):
                try:
                    with open(_abs(root, rel), "rb") as fh:
                        data = fh.read()
                except OSError:
                    continue
                if len(data) > MAX_FILE_BYTES:
                    too_big.append(rel)
                elif rel not in stored or stored[rel][0] != _sha(data):
                    files[rel] = data
            try:
                backend.put_many(files)
                if too_big:
                    raise ValueError(f"too large for the store: {', '.join(too_big[:3])}")
                backend.set_flag(SEED_FLAG, {"done": True, "files": len(files),
                                             "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
            except Exception as exc:
                log.error("PRIVATE_STORE_SEED_FAILED %s", exc)
                return False, f"Could not copy the private files into the store ({exc})."
            with _lock:
                for rel, (sha, _data) in stored.items():
                    _known[rel] = sha
                for rel, data in files.items():
                    _known[rel] = _sha(data)
                    _pending.pop(rel, None)
                _live_here.update(list_private_files(root, LIVE_GLOBS))
                _ready = _full_restore = True
            log.info("PRIVATE_STORE_SEEDED %d files", len(files))
            return True, f"Copied {len(files)} private files into the store."

        restored = 0
        here = set()
        for rel, (sha, data) in stored.items():
            path = _abs(root, rel)
            try:
                same = os.path.isfile(path) and _file_sha(path) == sha
                if not same and (first_boot or not os.path.isfile(path)):
                    _write(root, rel, data)
                    restored += 1
            except OSError as exc:
                log.error("PRIVATE_STORE_WRITE_FAILED %s: %s", rel, exc)
                return False, f"Could not write {rel}."
            if os.path.isfile(path):
                here.add(rel)
        if first_boot:
            # A LIVE file that came with the deploy but is not in the store was
            # deleted since (a closed report): it must not come back.
            for rel in list_private_files(root, LIVE_GLOBS):
                if rel not in stored:
                    try:
                        os.remove(_abs(root, rel))
                    except OSError:
                        pass
        with _lock:
            for rel, (sha, _data) in stored.items():
                _known[rel] = sha
            _live_here.update(here)
            _ready, _full_restore = True, first_boot
        log.info("PRIVATE_STORE_RESTORED %d files (%s)", restored, "first start" if first_boot else "missing only")
        return True, f"Restored {restored} private files."


# ----------------------------------------------------------- capture and flush
def capture(root: Optional[str] = None) -> None:
    """Read the changed private files now, so a file deleted before the flush
    (a finished game's log) is still stored. Never waits for the store."""
    if not wanted():
        return
    files = _changed(root or _repo_root())
    with _lock:
        _pending.update(files)


def flush(root: Optional[str] = None) -> Tuple[bool, str, int]:
    """Send what changed to the store. Returns (ok, message, files stored)."""
    if not wanted():
        return True, "", 0
    root = root or _repo_root()
    with _io_lock:
        backend = get_backend()
        if backend is None:
            capture(root)                            # keep what changed for when it opens
            return False, UNAVAILABLE, 0
        if not _ready:
            ok, message = startup(root)
            if not ok:
                # Archives do not depend on the restore: they are still stored below.
                log.error("PRIVATE_STORE_NOT_READY %s", message)
        on_disk = _changed(root)
        with _lock:
            files = dict(_pending)
            files.update(on_disk)                    # what is on disk now wins
            files = {rel: data for rel, data in files.items() if _known.get(rel) != _sha(data)}
            ready = _ready
            gone = [rel for rel in sorted(_live_here) if not os.path.isfile(_abs(root, rel))] if ready else []
        if not ready:                                # LIVE files wait for the restore
            files = {rel: data for rel, data in files.items() if group_of(rel) == "archive"}
        too_big = sorted(rel for rel, data in files.items() if len(data) > MAX_FILE_BYTES)
        for rel in too_big:
            files.pop(rel)
        try:
            backend.put_many(files)
            for rel in gone:
                backend.delete(rel)
        except Exception as exc:
            with _lock:
                _pending.update(files)               # keep them for the next attempt
            log.error("PRIVATE_STORE_SAVE_FAILED %s", exc)
            return False, f"Private data could not be saved to Google Cloud ({type(exc).__name__}).", 0
        with _lock:
            for rel, data in files.items():
                if _pending.get(rel) == data:
                    _pending.pop(rel, None)
                _known[rel] = _sha(data)
                if group_of(rel) == "live" and os.path.isfile(_abs(root, rel)):
                    _live_here.add(rel)
            for rel in gone:
                _live_here.discard(rel)
                _known.pop(rel, None)
                _pending.pop(rel, None)
        if too_big:
            return False, f"Too large to store in Google Cloud: {', '.join(too_big[:3])}.", len(files)
        if not ready:
            return False, "Private data is not fully saved: the store could not be read at startup.", len(files)
        return True, (f"Saved {len(files)} private file(s) to Google Cloud." if files or gone else ""), len(files)


def status() -> Dict[str, object]:
    with _lock:
        return {"enabled": wanted(), "ready": _ready, "full_restore": _full_restore,
                "known": len(_known), "pending": len(_pending)}
