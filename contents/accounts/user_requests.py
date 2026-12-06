"""What users ask the admin for: a new category, or more questions in one.

A request is written on the user's settings page and lands in the admin's
"User requests" page. The admin sets its status and may write a reply, which
the user sees on their own page. Requests are account data: they live in the
account store only, never in a file that is synced to GitHub.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from contents.accounts import store

KINDS = ("category", "questions")
# status: (English, Arabic)
STATUSES = {
    "open": ("Waiting", "قيد الانتظار"),
    "planned": ("Planned", "مخطط له"),
    "done": ("Done", "تم"),
    "declined": ("Not planned", "غير مخطط له"),
    "withdrawn": ("Withdrawn", "تم سحبه"),
}
ADMIN_STATUSES = ("open", "planned", "done", "declined")
MAX_SUBJECT = 80
MAX_DETAILS = 600
MAX_REPLY = 600
MAX_OPEN = 5          # requests one account may have waiting at a time
MAX_A_DAY = 10        # requests one account may send in 24 hours, whatever became of them


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _clean(text: Any, limit: int) -> str:
    return " ".join(str(text or "").split())[:limit]


def _newest_first(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return sorted(rows, key=lambda r: r.get("created_at") or "", reverse=True)


def mine(account_id: str) -> List[Dict[str, Any]]:
    return _newest_first(store.get_backend().list_requests(account_id)) if account_id else []


def everyone(status: Optional[str] = None) -> List[Dict[str, Any]]:
    rows = store.get_backend().list_requests()
    return _newest_first([r for r in rows if not status or r.get("status") == status])


def open_count() -> int:
    try:
        return len(everyone("open"))
    except Exception:
        return 0


def add(account: Dict[str, Any], kind: str, subject: str, details: str,
        category_id: str = "", category_name: str = "") -> Tuple[bool, str]:
    """Record a request from the signed-in account. (ok, message for the user)."""
    subject, details = _clean(subject, MAX_SUBJECT), _clean(details, MAX_DETAILS)
    if kind not in KINDS:
        return False, "Choose what you are asking for."
    if kind == "category" and not subject:
        return False, "Write the name of the category you would like."
    if kind == "questions" and not category_id:
        return False, "Choose the category that needs more questions."
    sent = mine(account["id"])
    if len([r for r in sent if r.get("status") == "open"]) >= MAX_OPEN:
        return False, f"You already have {MAX_OPEN} requests waiting. Withdraw one, or wait for an answer."
    day_ago = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(timespec="seconds")
    if len([r for r in sent if (r.get("created_at") or "") > day_ago]) >= MAX_A_DAY:
        return False, "You have sent many requests today. Please try again tomorrow."
    now = _now()
    store.get_backend().add_request({
        "id": "req_" + secrets.token_hex(6),
        "account_id": account["id"],
        "name": _clean(account.get("name"), 60),
        "kind": kind,
        "subject": subject,
        "details": details,
        "category_id": _clean(category_id, 40) if kind == "questions" else "",
        "category_name": _clean(category_name, 80) if kind == "questions" else "",
        "status": "open",
        "reply": "",
        "created_at": now,
        "updated_at": now,
    })
    return True, "Your request was sent. You can follow it here."


def withdraw(account_id: str, request_id: str) -> bool:
    """The user takes back their own waiting request."""
    backend = store.get_backend()
    found = backend.get_request(request_id)
    if not found or found.get("account_id") != account_id or found.get("status") != "open":
        return False
    return backend.update_request(request_id, {"status": "withdrawn", "updated_at": _now()})


def answer(request_id: str, status: str, reply: str) -> bool:
    """The admin sets the status and reply."""
    if status not in ADMIN_STATUSES:
        return False
    return store.get_backend().update_request(
        request_id, {"status": status, "reply": _clean(reply, MAX_REPLY), "updated_at": _now()})
