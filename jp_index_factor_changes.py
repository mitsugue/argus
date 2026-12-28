"""Nikkei 225 price adjustment factors on a given day (2026-12-28).

The factors are recovered once from a month-end weight table. Nikkei then
announces every later change (a stock split, a cap adjustment, the factor of a
new member) with its effective day. Without those the sum of the members stops
matching the index: from 2026-09-29 to 2026-12-28 no contribution could be
shown, because ten splits, one cap change and one more split were missing.

`ops/calendar/nikkei225_factor_changes.json` lists the announced changes, read
by hand from the notices. Only changes after the table's own date are applied,
so a newer table is never changed twice.

Pure functions apart from `load`: no clock, no store, no network.
"""
import hashlib
import json
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set

SCHEMA = "nikkei225-factor-changes-v1"
KINDS = ("SPLIT", "CAP", "ADDED")
FACTOR_BASIS = "RECOVERED_FROM_WEIGHTS_WITH_OFFICIAL_CHANGES"


def _positive(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 < value < 1000:
        return None
    return float(value)


def valid(document: Any) -> bool:
    """Every row complete, one change per code and day, and a split starts from a known factor."""
    if not isinstance(document, Mapping) or document.get("schemaVersion") != SCHEMA:
        return False
    rows, sources = document.get("rows"), document.get("sources") or {}
    if not isinstance(rows, list) or not rows:
        return False
    seen = set()
    for row in rows:
        day, code = str(row.get("effective") or ""), str(row.get("code") or "")
        if len(day) != 10 or len(code) != 4 or (day, code) in seen or row.get("kind") not in KINDS:
            return False
        if _positive(row.get("to")) is None or row.get("source") not in sources:
            return False
        if (_positive(row.get("from")) is None) != (row["kind"] == "ADDED"):
            return False
        seen.add((day, code))
    return True


def load(path: str) -> Optional[Dict[str, Any]]:
    try:
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
    except (OSError, ValueError):
        return None
    return document if valid(document) else None


def _between(changes: Optional[Mapping[str, Any]], after: Optional[str], through: str) -> List[Mapping[str, Any]]:
    """Changes effective after `after` and on or before `through`, oldest first."""
    rows = [row for row in (changes or {}).get("rows") or ()
            if (not after or row["effective"] > after) and row["effective"] <= through]
    return sorted(rows, key=lambda row: row["effective"])


def factors_on(day: str, base: Mapping[str, Any], base_as_of: Optional[str],
               changes: Optional[Mapping[str, Any]], members: Iterable[str]) -> Dict[str, float]:
    """{code: factor} for the members of `day`. A member with no known factor is left out."""
    current = {str(code): value for code, value in base.items()}
    for row in _between(changes, base_as_of, day):
        current[row["code"]] = row["to"]
    return {code: float(current[code]) for code in sorted(set(members)) if _positive(current.get(code)) is not None}


def splits_between(start: str, end: str, changes: Optional[Mapping[str, Any]]) -> Set[str]:
    """Codes whose factor changed inside the period only because of a split."""
    rows = _between(changes, start, end)
    other = {row["code"] for row in rows if row["kind"] != "SPLIT"}
    return {row["code"] for row in rows if row["kind"] == "SPLIT"} - other


def latest_applied(day: str, base_as_of: Optional[str], changes: Optional[Mapping[str, Any]]) -> Optional[str]:
    """The day the factors in use were last changed (the table's date when nothing was applied)."""
    rows = _between(changes, base_as_of, day)
    return rows[-1]["effective"] if rows else base_as_of


def identity(factors: Mapping[str, float]) -> str:
    """Short digest of one day's factors: a stored session built from other factors is rebuilt."""
    body = json.dumps(sorted((code, float(value)) for code, value in factors.items()), separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]
