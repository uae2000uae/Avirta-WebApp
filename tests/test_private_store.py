"""Private admin data (reports, game logs, AI batches, presets) is kept in
Google Cloud instead of GitHub. The store here is the in-memory stand-in."""
import os
import time

import pytest

from contents.admin_controls import private_store as ps

REPORT = "questionmanagement/reported_questions/R1.json"
BATCH = "questionmanagement/ai_generated_questions/b1.json"
PRESETS = "contents/admin_controls/saved_api_settings.json"
LOG = "contents/game_events/events/261206_room1.jsonl"


def write(root, rel, text, age=0):
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    if age:                                   # a copy that came with the deploy
        old = time.time() - age
        os.utime(path, (old, old))
    return text.encode()


def read(root, rel):
    path = os.path.join(root, *rel.split("/"))
    if not os.path.exists(path):
        return None
    with open(path, "rb") as fh:
        return fh.read()


@pytest.fixture()
def store():
    backend = ps.MemoryFiles()
    ps.set_backend(backend)
    yield backend
    ps.set_backend(None)


def restart(backend):
    """A new server process with the same store."""
    ps.set_backend(backend)


def test_without_the_switch_nothing_happens(tmp_path):
    ps.set_backend(None)
    write(str(tmp_path), REPORT, "{}")
    assert ps.startup(str(tmp_path), at_boot=True)[0]
    ps.capture(str(tmp_path))
    assert ps.flush(str(tmp_path)) == (True, "", 0)
    assert read(str(tmp_path), REPORT) == b"{}"


def test_the_first_start_copies_the_deployed_files_into_the_store(tmp_path, store):
    root = str(tmp_path)
    write(root, REPORT, '{"r": 1}', age=3600)
    write(root, LOG, '{"e": 1}\n', age=3600)
    write(root, "contents/questions/geo.json", "[]", age=3600)        # public: stays on GitHub
    write(root, "contents/admin_controls/.local_ai_keys.json", "{}", age=3600)
    ok, _ = ps.startup(root, at_boot=True)
    assert ok and sorted(store.files) == [LOG, REPORT]
    assert store.flags["seeded"]["done"] is True


def test_a_failed_first_copy_is_not_marked_done(tmp_path, store, monkeypatch):
    root = str(tmp_path)
    write(root, REPORT, "{}", age=3600)
    monkeypatch.setattr(store, "put_many", lambda files: (_ for _ in ()).throw(RuntimeError("down")))
    assert not ps.startup(root, at_boot=True)[0]
    assert "seeded" not in store.flags and not ps.status()["ready"]


def test_after_a_restart_the_files_the_app_reads_come_back(tmp_path, store):
    root = str(tmp_path)
    ps.startup(root, at_boot=True)                       # seeded, nothing yet
    write(root, REPORT, '{"r": 1}')
    write(root, PRESETS, '{"p": 1}')
    log = write(root, LOG, '{"e": 1}\n')
    ps.capture(root)
    os.remove(os.path.join(root, *LOG.split("/")))       # the game ended: its log is deleted
    assert ps.flush(root)[0]
    assert store.files[LOG] == log                       # ... and still stored

    fresh = str(tmp_path / "new-instance")               # an empty disk
    restart(store)
    assert ps.startup(fresh, at_boot=True)[0]
    assert read(fresh, REPORT) == b'{"r": 1}' and read(fresh, PRESETS) == b'{"p": 1}'
    assert read(fresh, LOG) is None                      # game logs are an archive: never restored


def test_the_store_wins_over_an_older_copy_shipped_with_a_deploy(tmp_path, store):
    root = str(tmp_path)
    ps.startup(root, at_boot=True)
    write(root, PRESETS, '{"p": "new"}')
    ps.flush(root)
    shipped = str(tmp_path / "deploy")
    write(shipped, PRESETS, '{"p": "old"}', age=3600)
    restart(store)
    ps.startup(shipped, at_boot=True)
    assert read(shipped, PRESETS) == b'{"p": "new"}'
    assert ps.flush(shipped)[0] and store.files[PRESETS] == b'{"p": "new"}'


def test_a_deleted_report_stays_deleted(tmp_path, store):
    root = str(tmp_path)
    write(root, REPORT, "{}", age=3600)
    write(root, BATCH, "{}", age=3600)
    ps.startup(root, at_boot=True)
    os.remove(os.path.join(root, *REPORT.split("/")))     # the admin closed the report
    assert ps.flush(root)[0] and REPORT not in store.files and BATCH in store.files
    shipped = str(tmp_path / "deploy")                   # the next deploy still ships the old file
    write(shipped, REPORT, "{}", age=3600)
    restart(store)
    ps.startup(shipped, at_boot=True)
    assert read(shipped, REPORT) is None and read(shipped, BATCH) == b"{}"


def test_nothing_is_uploaded_or_deleted_while_the_store_cannot_be_read(tmp_path, store, monkeypatch):
    """A restart with the store down: the disk is empty. Saving one preset must
    not replace the stored ones, and the empty folders must not read as deletions."""
    root = str(tmp_path)
    ps.startup(root, at_boot=True)
    write(root, REPORT, '{"r": 1}')
    write(root, PRESETS, '{"all": "presets"}')
    ps.flush(root)

    fresh = str(tmp_path / "new-instance")
    restart(store)
    real = store.live_files
    monkeypatch.setattr(store, "live_files", lambda: (_ for _ in ()).throw(RuntimeError("down")))
    assert not ps.startup(fresh, at_boot=True)[0]
    write(fresh, PRESETS, '{"only": "one"}')              # the admin saves a preset meanwhile
    log = write(fresh, LOG, '{"e": 1}\n')
    ok, _msg, _n = ps.flush(fresh)
    assert not ok                                        # reported, not hidden
    assert store.files[PRESETS] == b'{"all": "presets"}' and REPORT in store.files
    assert store.files[LOG] == log                       # game logs do not wait for the restore

    monkeypatch.setattr(store, "live_files", real)        # the store answers again
    assert ps.flush(fresh)[0]
    assert read(fresh, REPORT) == b'{"r": 1}'             # what was missing here came back
    assert store.files[PRESETS] == b'{"only": "one"}'     # what the admin wrote here is kept
    assert REPORT in store.files


def test_a_failed_save_is_kept_for_the_next_one(tmp_path, store, monkeypatch):
    root = str(tmp_path)
    ps.startup(root, at_boot=True)
    log = write(root, LOG, '{"e": 1}\n')
    ps.capture(root)
    os.remove(os.path.join(root, *LOG.split("/")))
    real = store.put_many
    monkeypatch.setattr(store, "put_many", lambda files: (_ for _ in ()).throw(RuntimeError("down")))
    assert not ps.flush(root)[0]
    monkeypatch.setattr(store, "put_many", real)
    assert ps.flush(root)[0] and store.files[LOG] == log


def test_a_file_too_large_for_the_store_is_reported(tmp_path, store):
    root = str(tmp_path)
    ps.startup(root, at_boot=True)
    write(root, BATCH, "x" * (ps.MAX_FILE_BYTES + 1))
    ok, message, _ = ps.flush(root)
    assert not ok and "Too large" in message and BATCH not in store.files


def test_a_store_that_cannot_be_opened_is_a_failure_not_switched_off(tmp_path, monkeypatch):
    """Switched on but unreachable must be reported: otherwise private data
    would go neither to GitHub nor to Google Cloud, and nobody would know."""
    root = str(tmp_path)
    ps.set_backend(None)
    monkeypatch.setattr(ps, "_backend_set", False)
    monkeypatch.setenv("PRIVATE_STORE", "firestore")

    def broken(self, database):
        raise RuntimeError("no credentials")
    monkeypatch.setattr(ps.FirestoreFiles, "__init__", broken)
    assert ps.enabled()
    assert not ps.startup(root, at_boot=True)[0]
    log = write(root, LOG, '{"e": 1}\n')
    ps.capture(root)
    os.remove(os.path.join(root, *LOG.split("/")))
    ok, message, _ = ps.flush(root)
    assert not ok and message == ps.UNAVAILABLE

    backend = ps.MemoryFiles()                              # it opens at a later try
    monkeypatch.setattr(ps, "_backend", backend)
    ps.flush(root)
    assert backend.files[LOG] == log
    ps.set_backend(None)


def test_a_new_worker_in_the_same_server_keeps_what_the_last_one_wrote(tmp_path, store):
    """The server can start a new worker process without a new disk. Files the
    previous worker wrote and had not saved yet must not be undone."""
    root = str(tmp_path)
    write(root, PRESETS, '{"p": "stored"}', age=3600)
    write(root, REPORT, "{}", age=3600)
    ps.startup(root, at_boot=True)                           # the container's first start
    write(root, PRESETS, '{"p": "saved, not synced yet"}')
    write(root, BATCH, '{"new": "batch"}')
    log = write(root, LOG, '{"e": 1}\n')

    restart(store)                                           # the worker dies, a new one starts
    assert ps.startup(root, at_boot=True)[0]
    assert read(root, PRESETS) == b'{"p": "saved, not synced yet"}'
    assert read(root, BATCH) == b'{"new": "batch"}'
    assert ps.flush(root)[0]
    assert store.files[PRESETS] == b'{"p": "saved, not synced yet"}'
    assert store.files[BATCH] == b'{"new": "batch"}' and store.files[LOG] == log
    assert REPORT in store.files


# ---- the Firestore side, against a stand-in client ----------------------------------------

class _Doc:
    def __init__(self, docs, key):
        self.docs, self.key = docs, key

    def get(self, timeout=None):
        doc = self.docs.get(self.key)
        return type("Snap", (), {"exists": doc is not None, "to_dict": lambda s: doc})()

    def set(self, data, timeout=None):
        self.docs[self.key] = dict(data)

    def delete(self, timeout=None):
        self.docs.pop(self.key, None)


class _Collection:
    def __init__(self):
        self.docs = {}

    def document(self, key):
        assert "/" not in key
        return _Doc(self.docs, key)

    def where(self, field, op, value):
        assert op == "=="
        rows = [d for d in self.docs.values() if d.get(field) == value]
        return type("Query", (), {"stream": lambda s, timeout=None: [
            type("Snap", (), {"to_dict": lambda s, d=d: d})() for d in rows]})()


class _Batch:
    def __init__(self):
        self.ops, self.commits = [], 0

    def set(self, ref, data):
        self.ops.append((ref, data))

    def commit(self, timeout=None):
        for ref, data in self.ops:
            ref.set(data)
        self.ops = []


def test_the_firestore_store_keeps_one_document_per_file():
    fs = object.__new__(ps.FirestoreFiles)
    fs._fs = type("FS", (), {"SERVER_TIMESTAMP": "now"})
    fs._files, fs._meta = _Collection(), _Collection()
    batches = []
    fs._client = type("Client", (), {"batch": lambda s: batches.append(_Batch()) or batches[-1]})()

    files = {REPORT: b'{"r": 1}', LOG: b'{"e": 1}\n'}
    files.update({f"questionmanagement/ai_generated_questions/b{n}.json": b"x" * 30_000 for n in range(250)})
    fs.put_many(files)
    assert len(fs._files.docs) == 252 and len(batches) > 1           # split into several writes
    stored = fs._files.docs[REPORT.replace("/", "~")]
    assert stored["path"] == REPORT and stored["group"] == "live" and stored["size"] == 8
    assert fs._files.docs[LOG.replace("/", "~")]["group"] == "archive"
    live = fs.live_files()
    assert live[REPORT] == (ps._sha(b'{"r": 1}'), b'{"r": 1}') and LOG not in live and len(live) == 251
    fs.delete(REPORT)
    assert REPORT not in fs.live_files()
    assert fs.get_flag("seeded") == {}
    fs.set_flag("seeded", {"done": True})
    assert fs.get_flag("seeded") == {"done": True}
