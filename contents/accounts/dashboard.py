"""Figures for the account page: how much of the bank an account has played."""
from __future__ import annotations

from typing import Any, Callable, Dict, Iterable, List, Optional


def _share(part: int, whole: int) -> float:
    return round(100.0 * part / whole, 1) if whole else 0.0


def bank_usage(items: Iterable[Dict[str, Any]], counts: Dict[str, int],
               name_of: Optional[Callable[[str], str]] = None) -> Dict[str, Any]:
    """Compare an account's play counts with the available bank.

    ``items`` are the questions (or photo cards) that can be played now.
    A question the account never played is absent from ``counts`` and is 0.

    Returns {"available", "played", "unplayed", "plays", "coverage",
             "categories": [{"id", "name", "available", "played", "unplayed",
                             "plays", "coverage"}, ...]}  (least covered first).
    """
    by_category: Dict[str, Dict[str, Any]] = {}
    for item in items:
        if not isinstance(item, dict) or not item.get("id") or not item.get("active", True):
            continue
        category_id = str(item.get("category_id") or "general")
        row = by_category.setdefault(category_id, {"id": category_id, "available": 0, "played": 0, "plays": 0})
        plays = int(counts.get(item["id"], 0) or 0)
        row["available"] += 1
        row["plays"] += plays
        if plays > 0:
            row["played"] += 1
    categories: List[Dict[str, Any]] = []
    for row in by_category.values():
        row["name"] = (name_of(row["id"]) if name_of else None) or row["id"].replace("_", " ").title()
        row["unplayed"] = row["available"] - row["played"]
        row["coverage"] = _share(row["played"], row["available"])
        categories.append(row)
    categories.sort(key=lambda r: (r["coverage"], r["name"]))
    available = sum(r["available"] for r in categories)
    played = sum(r["played"] for r in categories)
    return {
        "available": available,
        "played": played,
        "unplayed": available - played,
        "plays": sum(r["plays"] for r in categories),
        "coverage": _share(played, available),
        "categories": categories,
    }
