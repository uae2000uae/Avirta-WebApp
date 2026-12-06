"""Who is signed in on this browser, and what gets recorded about them.

The session cookie holds ``session['account']`` = {id, email, name, picture}
and, for the admin account, ``session['admin_authenticated']`` (the one flag
every admin page checks).
"""
from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from contents.accounts import google_auth, store

log = logging.getLogger(__name__)

LOCAL_ACCOUNT_ID = "local-dev"
MAX_REPORTS_KEPT = 200


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def on_cloud_run() -> bool:
    return bool(os.environ.get("K_SERVICE"))


def local_signin_allowed(remote_addr: Optional[str]) -> bool:
    """The local test sign-in: only off Cloud Run, only when Google sign-in is
    not set up, and only from this same computer."""
    return (not on_cloud_run() and not google_auth.is_configured()
            and remote_addr in ("127.0.0.1", "::1"))


def signin_required() -> bool:
    """Hosting a game needs an account once Google sign-in is set up."""
    return google_auth.is_configured() or os.environ.get("REQUIRE_SIGNIN") == "1"


def current_account() -> Optional[Dict[str, Any]]:
    """The signed-in account for this request, or None (also outside a request)."""
    try:
        from flask import has_request_context, session
        if not has_request_context():
            return None
        account = session.get("account")
        return account if isinstance(account, dict) and account.get("id") else None
    except Exception:
        return None


def current_account_id() -> Optional[str]:
    account = current_account()
    return account["id"] if account else None


def sign_in(flask_session, identity: Dict[str, Any], is_admin: bool) -> Dict[str, Any]:
    """Put the identity in the session and record the sign-in in its profile."""
    account_id = identity["id"]
    backend = store.get_backend()
    try:
        profile = backend.get_profile(account_id) or {}
        now = _now()
        fields = {
            "id": account_id,
            "email": identity.get("email", ""),
            "name": identity.get("name", ""),
            "picture": identity.get("picture", ""),
            "locale": identity.get("locale", "") or profile.get("locale", ""),
            "role": "admin" if is_admin else "user",
            "created_at": profile.get("created_at") or now,
            "last_login_at": now,
            "login_count": int(profile.get("login_count", 0) or 0) + 1,
        }
        for key, empty in (("settings", {}), ("game_settings", {}), ("reports", []),
                           ("games_hosted", 0), ("games_by_type", {})):
            if key not in profile:
                fields[key] = empty
        backend.merge_profile(account_id, fields)
    except Exception as exc:
        log.error("ACCOUNT_PROFILE_SAVE_FAILED %s: %s", account_id, exc)
    flask_session.permanent = True
    flask_session["account"] = {
        "id": account_id,
        "email": identity.get("email", ""),
        "name": identity.get("name", ""),
        "picture": identity.get("picture", ""),
    }
    flask_session["admin_authenticated"] = bool(is_admin)
    return flask_session["account"]


def sign_out(flask_session) -> None:
    flask_session.pop("account", None)
    flask_session.pop("admin_authenticated", None)


def record_game_hosted(account_id: Optional[str], game_type: str) -> None:
    """Count one hosted game on the account's profile (never raises)."""
    if not account_id:
        return
    try:
        backend = store.get_backend()
        profile = backend.get_profile(account_id) or {}
        by_type = dict(profile.get("games_by_type") or {})
        by_type[game_type] = int(by_type.get(game_type, 0) or 0) + 1
        backend.merge_profile(account_id, {
            "games_hosted": int(profile.get("games_hosted", 0) or 0) + 1,
            "games_by_type": by_type,
            "last_game_at": _now(),
        })
    except Exception as exc:
        log.error("ACCOUNT_GAME_COUNT_FAILED %s: %s", account_id, exc)


def record_report(account_id: Optional[str], report_id: str, question_id: str, reporter: str = "") -> None:
    """Remember that a question was reported from this account's game (never raises)."""
    if not account_id or not report_id:
        return
    try:
        backend = store.get_backend()
        profile = backend.get_profile(account_id) or {}
        reports = list(profile.get("reports") or [])
        reports.append({"report_id": report_id, "question_id": question_id,
                        "reporter": reporter or "", "at": _now()})
        backend.merge_profile(account_id, {"reports": reports[-MAX_REPORTS_KEPT:]})
    except Exception as exc:
        log.error("ACCOUNT_REPORT_SAVE_FAILED %s: %s", account_id, exc)


def game_setting(account_id: Optional[str], name: str, default: Any = None) -> Any:
    """An account's own value for a game setting, or ``default`` (the site-wide
    value). Nothing is editable by users yet; this is the one place to read it
    from once a setting is opened to them."""
    if not account_id:
        return default
    try:
        profile = store.get_backend().get_profile(account_id) or {}
        return (profile.get("game_settings") or {}).get(name, default)
    except Exception:
        return default
