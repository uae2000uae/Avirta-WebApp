"""Tests for the single GitHub sync (fake GitHub API, temp project folder)."""
import hashlib
import json
import os
import time

import pytest

from contents.admin_controls import github_sync


def blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


class FakeResp:
    def __init__(self, status, payload=None):
        self.status_code = status
        self._payload = payload or {}
        self.ok = 200 <= status < 300
        self.text = json.dumps(self._payload)

    def json(self):
        return self._payload


class FakeGitHub:
    """Just enough of the Git Data API for sync_once."""

    def __init__(self, root, remote_files=None, fail=None):
        self.token = "t"
        self.repo = "owner/repo"
        self.branch = "main"
        self.repo_root = root
        self.remote = dict(remote_files or {})  # path -> sha
        self.fail = fail
        self.commits = []
        self.blobs = []

    def _get(self, path):
        if self.fail == "network":
            import requests
            raise requests.ConnectionError("down")
        if self.fail == "auth":
            return FakeResp(401)
        if path.startswith("git/ref/heads/"):
            return FakeResp(200, {"object": {"sha": "head1"}})
        if path.startswith("git/commits/"):
            return FakeResp(200, {"tree": {"sha": "tree1"}})
        if path.startswith("git/trees/"):
            return FakeResp(200, {"tree": [{"path": p, "sha": s, "type": "blob"} for p, s in self.remote.items()]})
        return FakeResp(404)

    def _post(self, path, payload):
        if path == "git/blobs":
            self.blobs.append(payload)
            return FakeResp(201, {"sha": "b%d" % len(self.blobs)})
        if path == "git/trees":
            return FakeResp(201, {"sha": "tree2"})
        if path == "git/commits":
            self.commits.append(payload)
            return FakeResp(201, {"sha": "commit123456"})
        return FakeResp(404)

    def _patch(self, path, payload):
        return FakeResp(200, {})


def write(root, rel, text):
    path = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    return text.encode("utf-8")


@pytest.fixture()
def project(tmp_path, monkeypatch):
    root = str(tmp_path)
    monkeypatch.setattr(github_sync, "_repo_root", lambda: root)
    with github_sync._lock:
        github_sync._snapshot.clear()
        github_sync._baselines.pop(os.path.abspath(root), None)
        github_sync._state.update(status="idle", pending=[], last_success=None, last_failure=None, history=[])
    return root


def test_only_changed_data_files_are_committed(project):
    same = write(project, "contents/questions/geo.json", '[{"q": 1}]')
    write(project, "contents/questions/sci.json", '[{"q": 2}]')
    write(project, "datastore/usage/usage_x.json", "{}")
    write(project, "app.py", "print('source code is never synced')")
    write(project, "contents/admin_controls/.local_ai_keys.json", "{}")
    gh = FakeGitHub(project, {"contents/questions/geo.json": blob_sha(same)})
    ok, msg, files = github_sync.sync_once(["test"], gh=gh, root=project)
    assert ok and files == 2, msg
    assert len(gh.commits) == 1 and "[skip ci]" in gh.commits[0]["message"]
    assert len(gh.blobs) == 2


def test_up_to_date_makes_no_commit(project):
    data = write(project, "contents/questions/geo.json", "[]")
    gh = FakeGitHub(project, {"contents/questions/geo.json": blob_sha(data)})
    ok, msg, files = github_sync.sync_once(["test"], gh=gh, root=project)
    assert ok and files == 0 and not gh.commits and "up to date" in msg


def test_snapshot_keeps_files_deleted_after_request(project):
    tags = write(project, "contents/category_tags.json", '{"tags": []}')
    snap = github_sync._read_all(project)
    os.remove(os.path.join(project, "contents", "category_tags.json"))
    gh = FakeGitHub(project)
    ok, _msg, files = github_sync.sync_once(["tags"], gh=gh, root=project, snapshot=snap)
    assert ok and files == 1 and gh.blobs[0]["content"] == tags.decode()


def test_private_data_is_never_sent_to_github(project):
    """Reports, game logs, AI batches and admin settings are private: they go
    to Google Cloud (private_store.py), and GitHub keeps only what the site
    needs to load."""
    write(project, "contents/questions/geo.json", "[]")
    for rel in ("questionmanagement/reported_questions/R1.json",
                "contents/game_events/events/room1.jsonl",
                "contents/game_events/rooms/room1.json",
                "contents/game_events/used.json",
                "questionmanagement/ai_generated_questions/batch1.json",
                "contents/admin_controls/game_settings.json",
                "contents/admin_controls/saved_api_settings.json"):
        write(project, rel, "{}")
    assert github_sync.list_sync_files(project) == ["contents/questions/geo.json"]


def test_auth_failure_is_reported(project):
    write(project, "contents/questions/geo.json", "[]")
    ok, msg, _ = github_sync.sync_once(["test"], gh=FakeGitHub(project, fail="auth"), root=project)
    assert not ok and "token" in msg.lower()


def test_worker_records_failure_and_queues_requests(project, monkeypatch):
    write(project, "contents/questions/geo.json", "[]")
    calls = []
    events = []

    def fake_sync(reasons, gh=None, root=None, snapshot=None, full_check=False):
        calls.append(list(reasons))
        time.sleep(0.05)
        return False, "GitHub rejected the token (HTTP 401).", 0

    monkeypatch.setattr(github_sync, "sync_once", fake_sync)
    github_sync.set_event_hook(lambda level, message, detail: events.append(level))
    try:
        github_sync.request_sync("game ended (r1)")
        github_sync.request_sync("manual sync")  # arrives while the first is running -> queued, not dropped
        for _ in range(100):
            st = github_sync.get_status()
            if st["status"] == "failed" and not st["pending"] and github_sync._worker is None:
                break
            time.sleep(0.02)
        flat = [r for c in calls for r in c]
        assert "game ended (r1)" in flat and "manual sync" in flat
        failure = github_sync.current_failure()
        assert failure and failure["id"] and "token" in failure["message"].lower()
        assert "ERROR" in events
    finally:
        github_sync.set_event_hook(None)


def test_end_game_requests_sync_and_alerts_admin(client, monkeypatch):
    import app as app_module
    requested = []
    monkeypatch.setattr(app_module._github_sync, "request_sync", lambda reason, capture=True: (requested.append(reason) or (True, "ok")))
    with client.session_transaction() as s:
        s["admin_authenticated"] = True
        s["_csrf_token"] = "test-token"
    # Direct helper call inside a request context marks this browser as watching.
    with app_module.app.test_request_context("/"):
        from flask import session
        app_module._request_github_sync("game ended (abc)")
        assert session.get("sync_watch")
    assert requested == ["game ended (abc)"]

    with github_sync._lock:
        github_sync._state.update(last_failure={"id": "f1", "time": "2099-01-01T00:00:00+00:00",
                                                "message": "boom", "reasons": ["x"]}, last_success=None)
    data = client.get("/api/sync/alerts").get_json()
    assert data["watch"] and data["failure"]["id"] == "f1" and data["is_admin"]
    client.post("/api/sync/ack", json={"id": "f1"}, headers={"X-CSRFToken": _csrf(client)})
    assert client.get("/api/sync/alerts").get_json()["failure"] is None


def test_players_are_not_polled(client):
    assert client.get("/api/sync/alerts").get_json() == {"watch": False}


def _csrf(client):
    with client.session_transaction() as s:
        return s["_csrf_token"]


def test_files_untouched_since_start_are_never_pushed(project):
    """A new revision ships older copies of data files. If another revision
    updated one on GitHub since, the untouched copy must not roll it back."""
    write(project, "datastore/usage/usage_old_revision.json", '{"Q1": 10}')
    write(project, "contents/questions/geo.json", "[1]")
    github_sync.capture_baseline(project)            # the files as deployed
    newer = b'{"Q1": 12}'                             # the old revision synced 2 more uses
    gh = FakeGitHub(project, {"datastore/usage/usage_old_revision.json": blob_sha(newer)})
    write(project, "contents/questions/geo.json", "[1, 2]")                 # changed here
    mine = write(project, "datastore/usage/usage_this_revision.json", '{"Q2": 1}')  # created here
    ok, msg, files = github_sync.sync_once(["game ended"], gh=gh, root=project)
    assert ok and files == 2, msg
    pushed = {b["content"] for b in gh.blobs}
    assert mine.decode() in pushed and "[1, 2]" in pushed
    assert '{"Q1": 10}' not in pushed                 # the stale ledger stays on GitHub as 12


class NoGitHub:
    """A GitHub that must not be contacted: any call fails the test."""

    def __init__(self, root=None):
        self.token = None                 # even a missing token must not matter
        self.repo = "owner/repo"
        self.branch = "main"
        self.repo_root = root
        self.calls = 0

    def _get(self, path):
        self.calls += 1
        raise AssertionError("GitHub was contacted: " + path)

    _post = _patch = lambda self, path, payload=None: self._get(path)


def test_nothing_changed_never_contacts_github(project):
    """A game that ends changes no question, tag or photo card file: the sync
    must not ask GitHub anything (and must not fail for a missing token)."""
    write(project, "contents/questions/geo.json", "[1]")
    github_sync.capture_baseline(project)            # the files as deployed
    gh = NoGitHub(project)
    ok, msg, files = github_sync.sync_once(["game ended (r1)"], gh=gh, root=project)
    assert ok and files == 0 and gh.calls == 0, msg
    assert msg == github_sync.NOTHING_CHANGED


def test_changed_file_is_still_pushed_at_game_end(project):
    """The game-end request stays a safety net: a data file changed here and
    not yet on GitHub is sent with it."""
    write(project, "contents/questions/geo.json", "[1]")
    github_sync.capture_baseline(project)
    write(project, "contents/questions/geo.json", "[1, 2]")
    gh = FakeGitHub(project)
    ok, msg, files = github_sync.sync_once(["game ended (r1)"], gh=gh, root=project)
    assert ok and files == 1 and len(gh.commits) == 1, msg
    # Now it matches GitHub: the next game end is silent again.
    ok, msg, files = github_sync.sync_once(["game ended (r2)"], gh=NoGitHub(project), root=project)
    assert ok and files == 0 and msg == github_sync.NOTHING_CHANGED


def test_manual_sync_always_checks_github(project):
    """The admin button reports a missing token even when nothing changed."""
    write(project, "contents/questions/geo.json", "[1]")
    github_sync.capture_baseline(project)
    ok, msg, _ = github_sync.sync_once(["manual sync"], gh=NoGitHub(project), root=project, full_check=True)
    assert not ok and "GITHUB_TOKEN" in msg
    data = (project, "contents/questions/geo.json")
    gh = FakeGitHub(project, {data[1]: blob_sha(b"[1]")})
    ok, msg, files = github_sync.sync_once(["manual sync"], gh=gh, root=project, full_check=True)
    assert ok and files == 0 and "up to date" in msg


def _run_worker_for(reason):
    github_sync.request_sync(reason)
    for _ in range(200):
        st = github_sync.get_status()
        if st["status"] in ("success", "failed") and not st["pending"] and github_sync._worker is None:
            return st
        time.sleep(0.02)
    raise AssertionError("the sync worker did not finish")


def test_game_end_saves_private_data_without_github(project, monkeypatch):
    """Ending a game still saves its logs to Google Cloud, with no GitHub call."""
    write(project, "contents/questions/geo.json", "[1]")
    github_sync.capture_baseline(project)
    flushed = []
    monkeypatch.setattr(github_sync.private_store, "capture", lambda *a, **k: None)
    monkeypatch.setattr(github_sync.private_store, "flush",
                        lambda *a, **k: (flushed.append(1) or (True, "Saved 2 private file(s) to Google Cloud.", 2)))
    made = []
    monkeypatch.setattr(github_sync, "GitHubIntegration", lambda: made.append(NoGitHub(project)) or made[-1])
    st = _run_worker_for("game ended (r1)")
    assert st["status"] == "success", st["message"]
    assert flushed == [1] and made and all(g.calls == 0 for g in made)
    assert github_sync.current_failure() is None


def test_manual_sync_from_worker_does_the_full_check(project, monkeypatch):
    write(project, "contents/questions/geo.json", "[1]")
    github_sync.capture_baseline(project)
    seen = []
    monkeypatch.setattr(github_sync.private_store, "capture", lambda *a, **k: None)
    monkeypatch.setattr(github_sync.private_store, "flush", lambda *a, **k: (True, "", 0))

    def fake_sync(reasons, gh=None, root=None, snapshot=None, full_check=False):
        seen.append((list(reasons), full_check))
        return True, "Already up to date (0 data files checked).", 0

    monkeypatch.setattr(github_sync, "sync_once", fake_sync)
    _run_worker_for("game ended (r1)")
    _run_worker_for("manual sync")
    assert seen == [(["game ended (r1)"], False), (["manual sync"], True)]
