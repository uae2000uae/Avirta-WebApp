"""Google sign-in: the server-side redirect flow (OAuth 2.0 authorisation code).

The browser is sent to Google, Google sends it back with a one-time code, and
the server swaps that code for the user's identity over HTTPS. Nothing runs in
a pop-up, so it also works inside the installed phone app.

Needs two values, read through secret_loader (Secret Manager, or environment
variables of the same name): GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET.
ADMIN_GOOGLE_EMAIL names the Google account (or accounts, comma separated)
that gets admin access.
"""
from __future__ import annotations

import base64
import json
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlencode

import requests

from contents.admin_controls.secret_loader import get_secret

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")


class SignInError(Exception):
    """Sign-in could not be completed. The message is safe to show the user."""


# Found values are kept for the life of the process; a missing one is looked up
# again after a short while, so adding the secret later needs no code change
# and a missing secret does not cost a Secret Manager call on every request.
_MISSING_TTL = 300
_values: Dict[str, Any] = {}


def _value(name: str) -> str:
    cached = _values.get(name)
    if cached and (cached[0] or time.time() - cached[1] < _MISSING_TTL):
        return cached[0]
    try:
        value = (get_secret(name) or "").strip()
    except Exception:
        value = ""
    _values[name] = (value, time.time())
    return value


def reset_cache() -> None:
    """Read the settings again on next use (tests)."""
    _values.clear()


def client_id() -> str:
    return _value("GOOGLE_CLIENT_ID")


def is_configured() -> bool:
    return bool(client_id() and _value("GOOGLE_CLIENT_SECRET"))


def admin_emails() -> List[str]:
    return [e.strip().lower() for e in _value("ADMIN_GOOGLE_EMAIL").split(",") if e.strip()]


def is_admin_email(email: Optional[str]) -> bool:
    """True only for a configured admin address. With none configured, nobody is admin."""
    return bool(email) and email.strip().lower() in admin_emails()


def authorisation_url(redirect_uri: str, state: str, nonce: str) -> str:
    return AUTH_URL + "?" + urlencode({
        "client_id": client_id(),
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "prompt": "select_account",
    })


def _decode_id_token(token: str) -> Dict[str, Any]:
    try:
        payload = token.split(".")[1]
        payload += "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(payload.encode("ascii")))
    except Exception as exc:
        raise SignInError("Google sent an unreadable reply. Please try again.") from exc
    if not isinstance(data, dict):
        raise SignInError("Google sent an unreadable reply. Please try again.")
    return data


def exchange_code(code: str, redirect_uri: str, nonce: str, now: Optional[float] = None) -> Dict[str, Any]:
    """Swap the one-time code for the user's identity.

    Returns {"id", "email", "name", "picture", "locale"}. The ID token comes
    straight from Google's token endpoint over HTTPS, which is what vouches for
    it; its claims are still checked here (audience, issuer, expiry, nonce and
    a verified email).
    """
    try:
        reply = requests.post(TOKEN_URL, timeout=10, data={
            "code": code,
            "client_id": client_id(),
            "client_secret": _value("GOOGLE_CLIENT_SECRET"),
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        })
    except requests.RequestException as exc:
        raise SignInError("Could not reach Google. Please try again.") from exc
    if reply.status_code != 200:
        raise SignInError("Google did not accept the sign-in. Please try again.")
    try:
        token = reply.json().get("id_token")
    except ValueError:
        token = None
    if not token:
        raise SignInError("Google did not accept the sign-in. Please try again.")
    return identity_from_claims(_decode_id_token(token), nonce, now)


def identity_from_claims(claims: Dict[str, Any], nonce: str, now: Optional[float] = None) -> Dict[str, Any]:
    now = now or time.time()
    try:
        expires = float(claims.get("exp", 0))
    except (TypeError, ValueError):
        expires = 0
    if (claims.get("aud") != client_id() or claims.get("iss") not in ISSUERS
            or expires < now - 60 or not nonce or claims.get("nonce") != nonce):
        raise SignInError("The sign-in could not be verified. Please try again.")
    if not claims.get("sub") or not claims.get("email") or claims.get("email_verified") not in (True, "true"):
        raise SignInError("Your Google account needs a verified email address to sign in.")
    return {
        "id": str(claims["sub"]),
        "email": str(claims["email"]).lower(),
        "name": str(claims.get("name") or claims["email"].split("@")[0]),
        "picture": str(claims.get("picture") or ""),
        "locale": str(claims.get("locale") or ""),
    }
