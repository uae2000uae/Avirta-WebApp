"""Accounts: Google sign-in, the admin link, per-account data, the one-time
move of the old shared play counts, and the account page. Google is never
contacted: the code-for-identity exchange is replaced."""
import json
import os

import pytest

from contents.accounts import dashboard, google_auth, migration, store, usage
from contents.accounts import session as account_session
from contents.game_room import room_store
from contents.game_room.game_room import GameRoom

ADMIN = "boss@example.com"


@pytest.fixture()
def google(monkeypatch):
    """Google sign-in set up, with boss@example.com as the admin."""
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "client-123")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "shh")
    monkeypatch.setenv("ADMIN_GOOGLE_EMAIL", ADMIN)
    google_auth.reset_cache()

    def as_user(email, sub="sub-1", name="Sara Ali"):
        monkeypatch.setattr(google_auth, "exchange_code", lambda code, uri, nonce: {
            "id": sub, "email": email, "name": name, "picture": "", "locale": "en"})
    return as_user


def sign_in(client, next_url=None):
    client.get("/signin" + (f"?next={next_url}" if next_url else ""))
    client.get("/auth/google")
    with client.session_transaction() as s:
        state = s["oauth_state"]
    return client.get(f"/auth/google/callback?code=abc&state={state}")


# ---- sign-in -----------------------------------------------------------------

def test_google_sign_in_creates_the_account_and_its_data_store(client, google):
    google("sara@example.com")
    assert sign_in(client).status_code == 302
    with client.session_transaction() as s:
        assert s["account"]["email"] == "sara@example.com" and not s.get("admin_authenticated")
    profile = store.get_backend().get_profile("sub-1")
    assert profile["role"] == "user" and profile["login_count"] == 1 and profile["created_at"]
    assert profile["settings"] == {} and profile["game_settings"] == {} and profile["reports"] == []
    assert usage.counts("sub-1") == {}                      # nothing is created until a question is played


def test_only_the_admin_google_account_gets_admin_access(client, google):
    google("sara@example.com")
    sign_in(client)
    assert b"Admin sign-in" in client.get("/admin").data    # signed in, but not the admin
    client.post("/signout", data={"csrf_token": _csrf(client)})
    google(ADMIN.upper(), sub="sub-admin")                  # email match ignores case
    sign_in(client)
    with client.session_transaction() as s:
        assert s["admin_authenticated"] is True
    assert b"admin-dashboard" in client.get("/admin").data
    assert store.get_backend().get_profile("sub-admin")["role"] == "admin"


def test_nobody_is_admin_when_no_admin_email_is_set(monkeypatch):
    monkeypatch.setenv("ADMIN_GOOGLE_EMAIL", "")
    google_auth.reset_cache()
    assert not google_auth.is_admin_email("anyone@example.com") and not google_auth.is_admin_email("")


def test_the_old_password_login_is_gone(client, google):
    with client.session_transaction() as s:
        s["_csrf_token"] = "t"
    reply = client.post("/admin", data={"password": "123333", "csrf_token": "t"})
    assert reply.status_code == 302 and "/signin" in reply.headers["Location"]
    with client.session_transaction() as s:
        assert not s.get("admin_authenticated")


def test_a_wrong_state_or_a_cancelled_sign_in_signs_nobody_in(client, google):
    google("sara@example.com")
    client.get("/auth/google")
    assert client.get("/auth/google/callback?code=abc&state=forged").status_code == 302
    client.get("/auth/google")
    client.get("/auth/google/callback?error=access_denied")
    with client.session_transaction() as s:
        assert "account" not in s


def test_identity_claims_are_checked(google):
    good = {"aud": "client-123", "iss": "https://accounts.google.com", "exp": 2000, "nonce": "n",
            "sub": "1", "email": "A@Example.com", "email_verified": True, "name": "A"}
    assert google_auth.identity_from_claims(good, "n", now=1000)["email"] == "a@example.com"
    for change in ({"aud": "someone-else"}, {"iss": "https://evil.example"}, {"exp": 10},
                   {"nonce": "other"}, {"email_verified": False}, {"sub": ""}):
        with pytest.raises(google_auth.SignInError):
            google_auth.identity_from_claims(dict(good, **change), "n", now=1000)


def test_sign_in_goes_to_google_with_this_sites_return_address(client, google):
    reply = client.get("/auth/google")
    target = reply.headers["Location"]
    assert target.startswith("https://accounts.google.com/") and "client_id=client-123" in target
    assert "redirect_uri=http%3A%2F%2Flocalhost%2Fauth%2Fgoogle%2Fcallback" in target


def test_after_sign_in_people_return_only_to_pages_on_this_site(client, google):
    google("sara@example.com")
    assert sign_in(client, "/account").headers["Location"].endswith("/account")
    client.post("/signout", data={"csrf_token": _csrf(client)})
    assert "evil.example" not in sign_in(client, "//evil.example/x").headers["Location"]


def test_local_test_sign_in_is_refused_on_the_live_site(client, monkeypatch):
    monkeypatch.setenv("K_SERVICE", "avirta")
    with client.session_transaction() as s:
        s["_csrf_token"] = "t"
    assert client.post("/auth/local", data={"csrf_token": "t"}).status_code == 404
    monkeypatch.delenv("K_SERVICE")
    assert client.post("/auth/local", data={"csrf_token": "t"}).status_code == 302   # this computer only
    with client.session_transaction() as s:
        assert s["account"]["id"] == account_session.LOCAL_ACCOUNT_ID


def _csrf(client):
    with client.session_transaction() as s:
        s["_csrf_token"] = "t"
    return "t"


# ---- hosts sign in, players do not ---------------------------------------------

def test_hosting_needs_an_account_but_joining_does_not(client, google):
    for path in ("/create_room", "/fastest/create_room", "/hex/create_room",
                 "/survival/create_room", "/ladder/create_room", "/photowall/create_room"):
        reply = client.get(path)
        assert reply.status_code == 302 and "/signin?next=" in reply.headers["Location"], path
    assert client.get("/join_room").status_code == 200
    google("sara@example.com")
    sign_in(client)
    assert client.get("/create_room").status_code == 200


def test_without_google_set_up_anyone_can_still_host(client):
    assert client.get("/create_room").status_code == 200


# ---- counts follow the host of the game ----------------------------------------

def test_a_room_remembers_its_host_and_keeps_it_through_a_restart(app):
    with app.test_request_context("/"):
        from flask import session
        session["account"] = {"id": "host-a", "email": "a@example.com", "name": "A", "picture": ""}
        room = GameRoom("room_t1", "Test", "Ali", ["geo"])
    assert room.owner_account_id == "host-a"
    assert room_store.loads(room_store.dumps(room)).owner_account_id == "host-a"
    assert GameRoom("room_t2", "Test", "Ali").owner_account_id is None     # no host: the guest counter


def test_a_new_room_is_counted_on_its_hosts_profile():
    seen = []
    rooms = room_store.PersistentRooms(on_new_room=seen.append)
    room = GameRoom("room_t3", "Test", "Ali")
    rooms["room_t3"] = room
    rooms["room_t3"] = room                                 # saving it again is not a new game
    assert seen == [room]
    account_session.record_game_hosted("host-a", "The Hive")
    account_session.record_game_hosted("host-a", "The Hive")
    profile = store.get_backend().get_profile("host-a")
    assert profile["games_hosted"] == 2 and profile["games_by_type"] == {"The Hive": 2}


def test_a_report_is_kept_on_the_account_it_came_from():
    account_session.record_report("host-a", "R0000009", "Q0000001", reporter="Sara")
    reports = store.get_backend().get_profile("host-a")["reports"]
    assert reports[0]["report_id"] == "R0000009" and reports[0]["reporter"] == "Sara"


# ---- the one-time move of the old shared counts --------------------------------

def old_data(tmp_path):
    questions, ledgers = tmp_path / "questions", tmp_path / "usage"
    questions.mkdir()
    ledgers.mkdir()
    (questions / "geo.json").write_text(json.dumps([
        {"id": "Q1", "question": "A?", "use_count": 2}, {"id": "Q2", "question": "B?", "use_count": 0},
        {"id": "Q3", "question": "C?"}]), encoding="utf-8")
    (ledgers / "usage_one.json").write_text(json.dumps({"Q1": 3, "Q3": 1}), encoding="utf-8")
    (ledgers / "usage_two.json").write_text(json.dumps({"Q1": 1, "P1": 4}), encoding="utf-8")
    return [str(questions)], str(ledgers)


def test_old_counts_move_into_the_admin_account_once(tmp_path):
    dirs, ledgers = old_data(tmp_path)
    assert migration.legacy_totals(dirs, ledgers) == {"Q1": 6, "Q3": 1, "P1": 4}
    assert migration.strip_use_counts(dirs) == 0            # never before the counts are safe
    assert migration.claim_legacy_usage("sub-admin", dirs, ledgers) == {"questions": 3, "plays": 11}
    assert usage.counts("sub-admin") == {"Q1": 6, "Q3": 1, "P1": 4}
    assert migration.claim_legacy_usage("sub-admin", dirs, ledgers) is None      # a second sign-in adds nothing
    assert migration.claim_legacy_usage("someone-else", dirs, ledgers) is None
    usage.reset_cache()
    assert usage.counts("sub-admin")["Q1"] == 6 and usage.counts("someone-else") == {}


def test_counters_are_removed_from_the_data_files_and_nothing_else_changes(tmp_path):
    dirs, ledgers = old_data(tmp_path)
    migration.claim_legacy_usage("sub-admin", dirs, ledgers)
    assert migration.strip_use_counts(dirs) == 1
    rows = json.load(open(os.path.join(dirs[0], "geo.json"), encoding="utf-8"))
    assert rows == [{"id": "Q1", "question": "A?"}, {"id": "Q2", "question": "B?"}, {"id": "Q3", "question": "C?"}]
    assert migration.strip_use_counts(dirs) == 0            # nothing left to do


def test_a_failed_move_changes_nothing_and_can_be_tried_again(tmp_path, monkeypatch):
    dirs, ledgers = old_data(tmp_path)
    backend = store.get_backend()

    def broken(account_id, deltas):
        raise OSError("disk full")
    monkeypatch.setattr(backend, "add_usage", broken)
    assert migration.claim_legacy_usage("sub-admin", dirs, ledgers) is None
    assert not migration.is_claimed() and migration.strip_use_counts(dirs) == 0
    monkeypatch.undo()
    store.set_backend(backend)
    assert migration.claim_legacy_usage("sub-admin", dirs, ledgers) == {"questions": 3, "plays": 11}
    assert usage.counts("sub-admin")["Q1"] == 6             # added once, not twice


def test_nothing_is_moved_or_removed_when_the_store_cannot_be_read(tmp_path, monkeypatch):
    dirs, ledgers = old_data(tmp_path)

    def down(name):
        raise OSError("store is down")
    monkeypatch.setattr(store.get_backend(), "get_system", down)
    assert migration.claim_state() is None
    assert migration.claim_legacy_usage("sub-admin", dirs, ledgers) is None
    assert migration.strip_use_counts(dirs) == 0
    assert "use_count" in json.load(open(os.path.join(dirs[0], "geo.json"), encoding="utf-8"))[0]


def test_on_the_live_site_only_the_durable_store_may_take_the_old_counts(tmp_path, monkeypatch):
    dirs, ledgers = old_data(tmp_path)
    monkeypatch.setenv("K_SERVICE", "avirta")               # live site, but only local files to write to
    assert not store.is_durable()
    assert migration.claim_legacy_usage("sub-admin", dirs, ledgers) is None
    assert migration.strip_use_counts(dirs) == 0 and not migration.is_claimed()


def test_saving_a_question_keeps_its_old_count_until_the_counts_are_moved(tmp_path):
    from questionmanagement.categories_questions.question_uploader import QuestionUploader
    folder = tmp_path / "questions"
    folder.mkdir()
    (folder / "geo.json").write_text(json.dumps([{
        "id": "Q1", "type": "text", "question": "A?", "correct_answer": "B", "points": 100, "use_count": 2}]),
        encoding="utf-8")
    uploader = QuestionUploader(str(folder))
    uploader.load_questions()
    assert uploader.update_question("Q1", {"reported": True})[0]      # e.g. a player reports it
    saved = lambda: json.load(open(folder / "geo.json", encoding="utf-8"))[0]
    assert saved()["use_count"] == 2
    assert migration.claim_legacy_usage("sub-admin", [str(folder)], str(tmp_path / "none")) == {"questions": 1, "plays": 2}
    assert uploader.update_question("Q1", {"question": "Edited?"})[0]
    assert "use_count" not in saved()


def test_an_old_password_session_is_not_admin_on_the_live_site(client, google, monkeypatch):
    monkeypatch.setenv("K_SERVICE", "avirta")
    with client.session_transaction() as s:
        s["admin_authenticated"] = True                     # a cookie from the password days
    assert b"Admin sign-in" in client.get("/admin").data
    with client.session_transaction() as s:
        assert not s.get("admin_authenticated")


def test_the_admin_takes_over_the_old_counts_at_first_sign_in(client, google, monkeypatch):
    monkeypatch.setattr(migration, "legacy_totals", lambda dirs=None, ledgers=None: {"Q0000001": 5})
    google(ADMIN, sub="sub-admin")
    sign_in(client)
    assert usage.counts("sub-admin") == {"Q0000001": 5} and migration.is_claimed()


# ---- the account page -----------------------------------------------------------

def test_bank_usage_compares_what_was_played_with_what_is_available():
    items = [{"id": "Q1", "category_id": "geo"}, {"id": "Q2", "category_id": "geo"},
             {"id": "Q3", "category_id": "art"}, {"id": "Q4", "category_id": "art", "active": False}]
    result = dashboard.bank_usage(items, {"Q1": 3, "Q9": 7}, {"geo": "Geography"}.get)
    assert (result["available"], result["played"], result["unplayed"], result["plays"]) == (3, 1, 2, 3)
    assert result["coverage"] == 33.3
    assert [(r["name"], r["available"], r["played"], r["coverage"]) for r in result["categories"]] == \
        [("Art", 1, 0, 0.0), ("Geography", 2, 1, 50.0)]     # least covered first


def test_the_account_page_needs_sign_in_and_shows_the_bank(client, google):
    assert "/signin" in client.get("/account").headers["Location"]
    google("sara@example.com")
    sign_in(client)
    page = client.get("/account")
    assert page.status_code == 200 and b"Question bank" in page.data and b"sara@example.com" in page.data
    assert b"All accounts" not in page.data                 # the list of accounts is for the admin


# ---- install as an app ------------------------------------------------------------

def test_the_app_can_be_installed_with_real_icons(client, app):
    manifest = json.loads(client.get("/static/manifest.webmanifest").data)
    assert manifest["display"] == "standalone" and manifest["start_url"].startswith("/")
    from PIL import Image
    for icon in manifest["icons"]:
        path = os.path.join(app.root_path, icon["src"].lstrip("/"))
        with Image.open(path) as image:
            assert "x".join(map(str, image.size)) == icon["sizes"], icon["src"]
    assert {i["purpose"] for i in manifest["icons"]} == {"any", "maskable"}
    home = client.get("/").data
    assert b'rel="manifest"' in home and b"apple-touch-icon" in home and b'data-action="install-app"' in home
    worker = client.get("/sw.js")
    assert worker.status_code == 200 and worker.headers["Service-Worker-Allowed"] == "/"
    assert b"navigate" in worker.data and client.get("/offline").status_code == 200


# ---- a whole game: the plays land on the host's account ------------------------------

def test_a_hosted_game_counts_its_questions_on_the_hosts_account(client, google):
    import app as app_module
    google("sara@example.com", sub="sub-sara")
    sign_in(client)
    token = _csrf(client)
    reply = client.post("/survival/create_room", data={
        "room_name": "Test", "host_name": "Sara", "question_types": ["multiple_choice", "true_false", "text"],
        "csrf_token": token})
    with client.session_transaction() as s:
        room_id = s.get("room_id")
    assert reply.status_code == 302 and room_id, "the room was not created"
    try:
        room = app_module.game_rooms[room_id]
        assert room.owner_account_id == "sub-sara"
        send = lambda action: client.post("/survival/action", data={"room_id": room_id, "action": action},
                                          headers={"X-CSRFToken": token})
        assert send("show_question").get_json()["success"]
        played = room.current_question["id"]
        assert send("reveal_answer").get_json()["success"]
        assert usage.counts("sub-sara") == {played: 1}       # started counting at the first use
        assert usage.counts(None) == {}                      # not on the shared guest counter
        profile = store.get_backend().get_profile("sub-sara")
        assert profile["games_hosted"] == 1 and profile["games_by_type"] == {"Survival": 1}
    finally:
        app_module.game_rooms.pop(room_id, None)
        app_module.game_status_manager.cleanup_room_data(room_id)
