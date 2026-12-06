"""The game settings a host plays with.

Every signed-in host may choose their own values for the four game settings
on their settings page. A host who has not chosen plays with the site's
values, which the admin sets on Admin Controls.

    default_time_limit        the host's choice, within a fixed range
    questions_per_category    the host's choice, within a fixed range
    max_players_per_room      the host's choice, never above the admin's value
    max_categories_per_room   the host's choice, never above the admin's value

The limits are applied every time a value is read, so when the admin lowers a
ceiling, hosts who had chosen more follow it at once.

A game always uses the settings of the account that created it (the room's
``owner_account_id``), never those of whoever happens to be looking at it:
players on phones are guests, and may be signed in to an account of their own.

The admin account that owns the site settings (site_settings.py) has no
separate values: its settings ARE the site's.
"""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable, Dict, Optional, Tuple

from contents.accounts import site_settings, store

log = logging.getLogger(__name__)

# name: (lowest, highest, value when nothing is set anywhere, the admin's value is a ceiling)
RULES: Dict[str, Tuple[int, int, int, bool]] = {
    "default_time_limit": (10, 120, 30, False),
    "max_players_per_room": (2, 8, 8, True),
    "max_categories_per_room": (3, 7, 7, True),
    "questions_per_category": (5, 10, 5, False),
}
KEYS = tuple(RULES)

_site_source: Callable[[], Dict[str, Any]] = dict
_lock = threading.Lock()
_cache: Dict[str, Tuple[float, Dict[str, int]]] = {}
_TTL = 60


def configure(site_source: Callable[[], Dict[str, Any]]) -> None:
    """Tell this module where the site's settings are (AdminSetup.game_settings)."""
    global _site_source
    _site_source = site_source


def _as_int(value: Any) -> Optional[int]:
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def site(name: str) -> int:
    """The site's value: what the admin set, as it is."""
    try:
        value = _as_int((_site_source() or {}).get(name))
    except Exception:
        value = None
    return value if value and value > 0 else RULES[name][2]


def allowed(name: str) -> Tuple[int, int]:
    """(lowest, highest) a host may choose."""
    low, high, _default, ceiling = RULES[name]
    if ceiling:
        high = max(low, min(high, site(name)))
    return low, high


def own(account_id: Optional[str]) -> Dict[str, int]:
    """What this host chose themselves (only the settings they changed)."""
    if not account_id or account_id == site_settings.owner_id():
        return {}
    with _lock:
        hit = _cache.get(account_id)
        if hit and time.time() - hit[0] < _TTL:
            return dict(hit[1])
    try:
        profile = store.get_backend().get_profile(account_id) or {}
    except Exception as exc:
        log.error("HOST_SETTINGS_READ_FAILED %s", exc)
        return dict(hit[1]) if hit else {}
    raw = profile.get("game_settings")
    chosen = {}
    for name in KEYS:
        value = _as_int((raw or {}).get(name)) if isinstance(raw, dict) else None
        if value is not None:
            chosen[name] = value
    with _lock:
        _cache[account_id] = (time.time(), chosen)
    return dict(chosen)


def get(name: str, account_id: Optional[str] = None) -> int:
    """The value a game of this host uses."""
    chosen = own(account_id).get(name)
    if chosen is None:
        return site(name)
    low, high = allowed(name)
    return max(low, min(high, chosen))


def for_room(name: str, room: Any) -> int:
    """The value for a game that exists: its host's, whoever is asking."""
    return get(name, getattr(room, "owner_account_id", None))


def everything(account_id: Optional[str]) -> Dict[str, Dict[str, Any]]:
    """For the settings page: each setting's value, range, the site's value,
    and whether the host chose it."""
    chosen = own(account_id)
    is_owner = bool(account_id) and account_id == site_settings.owner_id()
    out = {}
    for name in KEYS:
        # The admin who owns the site settings sets the ceilings, so is not held by them.
        low, high = RULES[name][:2] if is_owner else allowed(name)
        out[name] = {"value": get(name, account_id), "low": low, "high": high,
                     "site": site(name), "chosen": name in chosen}
    return out


def site_values(values: Dict[str, Any]) -> Dict[str, int]:
    """What the admin typed for the site's own settings, each kept inside its
    fixed range. The caller saves them through AdminSetup, which keeps the rest
    of the site settings (the AI configuration) as it is."""
    out = {}
    for name in KEYS:
        value = _as_int(values.get(name))
        if value is not None:
            low, high = RULES[name][:2]
            out[name] = max(low, min(high, value))
    return out


def save(account_id: str, values: Dict[str, Any]) -> Dict[str, int]:
    """Store the host's choices (only the four settings, each kept inside its
    range). Returns what was stored. Not for the account that owns the site
    settings: that one saves through AdminSetup."""
    if not account_id or account_id == site_settings.owner_id():
        raise ValueError("the site settings are saved on Admin Controls")
    # Second lock on the same door: if the owner could not be looked up just
    # now, the site settings are still recognisable by what they hold (the AI
    # configuration). They must never be replaced by a host's four values.
    current = (store.get_backend().get_profile(account_id) or {}).get("game_settings")
    if isinstance(current, dict) and any(name not in RULES for name in current):
        raise ValueError("this account holds the site settings")
    chosen = {}
    for name in KEYS:
        value = _as_int(values.get(name))
        if value is None:
            continue
        low, high = allowed(name)
        chosen[name] = max(low, min(high, value))
    store.get_backend().replace_profile_field(account_id, "game_settings", chosen)
    with _lock:
        _cache[account_id] = (time.time(), dict(chosen))
    return chosen


def reset(account_id: str) -> None:
    """Back to the site's values."""
    save(account_id, {})


def reset_cache() -> None:
    with _lock:
        _cache.clear()
