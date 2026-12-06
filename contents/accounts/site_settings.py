"""The game settings live in the admin account.

The settings on Admin Controls (time limit, players per room, categories and
questions per game, the AI configuration) are stored in the ``game_settings``
of one account: the admin who owns them. They still apply to every game on the
site, because nothing is opened to other users yet; each account has the same
``game_settings`` slot for the day some of them are.

Which account owns them is recorded once, in the store's system area, the
first time an admin uses the site after this was introduced. At that moment
the values in use (read from the old ``game_settings.json``) are copied into
the account, so nothing changes for players.

Until an owner exists, or if the store cannot be reached, AdminSetup keeps
using the old file, exactly as before.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Dict, Optional

from contents.accounts import store

log = logging.getLogger(__name__)

FLAG = "game_settings_owner"

_lock = threading.Lock()
_owner: Dict[str, Any] = {"id": None, "checked": 0.0}
_RECHECK = 60


def owner_id() -> Optional[str]:
    """The account that holds the game settings, or None when there is none yet
    (or the store did not answer). A found owner is remembered; "none" is looked
    up again at most once a minute."""
    with _lock:
        if _owner["id"] or time.time() - _owner["checked"] < _RECHECK:
            return _owner["id"]
        _owner["checked"] = time.time()
        try:
            _owner["id"] = store.get_backend().get_system(FLAG).get("account_id") or None
        except Exception as exc:
            log.error("GAME_SETTINGS_OWNER_UNKNOWN %s", exc)
        return _owner["id"]


def load() -> Optional[Dict[str, Any]]:
    """The settings stored in the owner's account, or None to use the old file."""
    account_id = owner_id()
    if not account_id:
        return None
    try:
        profile = store.get_backend().get_profile(account_id) or {}
    except Exception as exc:
        log.error("GAME_SETTINGS_LOAD_FAILED %s", exc)
        return None
    settings = profile.get("game_settings")
    return settings if isinstance(settings, dict) and settings else None


def save(settings: Dict[str, Any]) -> bool:
    """Store the settings in the owner's account. False when there is no owner
    yet (the caller then writes the old file); raises if the store fails."""
    account_id = owner_id()
    if not account_id:
        return False
    store.get_backend().replace_profile_field(account_id, "game_settings", dict(settings))
    return True


def adopt(account_id: Optional[str], settings: Dict[str, Any]) -> bool:
    """Make ``account_id`` the owner and copy the settings in use into it. Does
    nothing when there already is an owner, or when the store would not survive
    a restart. True only when this call did the move."""
    if not account_id or owner_id() or not store.is_durable():
        return False
    backend = store.get_backend()
    try:
        found = backend.get_system(FLAG).get("account_id")
        if found:
            with _lock:
                _owner["id"] = found            # an owner the earlier look-up missed
            return False
        backend.replace_profile_field(account_id, "game_settings", dict(settings))
        backend.set_system(FLAG, {"account_id": account_id, "at": time.strftime("%Y-%m-%dT%H:%M:%S%z")})
    except Exception as exc:
        log.error("GAME_SETTINGS_MOVE_FAILED %s", exc)
        return False
    with _lock:
        _owner["id"] = account_id
    log.info("GAME_SETTINGS_MOVED to the admin account")
    return True


def reset_cache() -> None:
    with _lock:
        _owner.update(id=None, checked=0.0)
