"""Notices a Nikkei 225 factor or member change that was never entered (2026-12-28).

Nikkei announces every change of a price adjustment factor, and each one is
entered by hand (`ops/calendar/nikkei225_factor_changes.json`). From 2026-09-29
to 2026-12-28 thirteen of them were missing and nothing said so.

The divisor implied by the members (sum of price x factor / index close) stays
the same to about 0.00002% from one session to the next. A split entered with
its new factor leaves it unchanged; one that was not entered moves it on that
day. Only a cap change, an added member or a replacement moves it rightly, and
those days are in the two lists.

Pure functions: no clock, no store, no network.
"""
from typing import Any, Dict, Iterable, List, Mapping, Optional

# Ten times the largest move in 60 real sessions (0.000016%); the smallest
# change Nikkei announced since 2026-09 moved it by more than 0.02%.
STEP_TOLERANCE = 2e-6


def _divisor(row: Any, identity: Optional[str]) -> Optional[float]:
    """The session's divisor, or None while it waits to be built from its own day's factors."""
    if not isinstance(row, Mapping) or not identity or row.get("factorIdentity") != identity:
        return None
    value = row.get("impliedDivisor")
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not value > 0:
        return None
    return None if (row.get("coverage") or {}).get("missingPriceCount") else float(value)


def _explained(after: str, through: str, factor_changes: Any, constituent_changes: Any) -> bool:
    """A change that moves the divisor by itself is entered for a day in (after, through]."""
    days = [row.get("effective") for row in (factor_changes or {}).get("rows") or () if row.get("kind") != "SPLIT"]
    days += [row.get("effective") for row in (constituent_changes or {}).get("rows") or ()]
    return any(after < str(day or "") <= through for day in days)


def splits_of_day(bars: Mapping[str, Any], members: Iterable[str]) -> Dict[str, float]:
    """{code: adjustment factor} of the members J-Quants marks as split on this day."""
    out = {}
    for code in sorted(set(members)):
        value = (bars.get(code) or {}).get("AdjFactor") if isinstance(bars.get(code), Mapping) else None
        if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 and value != 1:
            out[code] = float(value)
    return out


def missing_changes(*, history: Mapping[str, Any], identities: Mapping[str, str], factor_changes: Any,
                    constituent_changes: Any, splits: Optional[Mapping[str, Any]] = None) -> List[Dict[str, Any]]:
    """Sessions where the divisor moved with nothing entered to explain it, newest first.

    On a day with an entered change the divisor moves rightly, so there only a
    marked split that is not in the list counts.
    """
    usable = [(day, value) for day in sorted(history or {})
              for value in [_divisor(history[day], identities.get(day))] if value is not None]
    entered = {(row.get("effective"), row.get("code")) for row in (factor_changes or {}).get("rows") or ()}
    out = []
    for (before, old), (day, new) in zip(usable, usable[1:]):
        step = new / old - 1
        if abs(step) <= STEP_TOLERANCE:
            continue
        codes = sorted({str(code) for marked, rows in (splits or {}).items() if before < marked <= day
                        for code in rows or {} if (marked, code) not in entered})
        if _explained(before, day, factor_changes, constituent_changes) and not codes:
            continue
        out.append({"date": day, "previousDate": before, "divisorChangePct": round(step * 100, 6),
                    "splitCodes": codes})
    return out[::-1]


def members_without_price(history: Mapping[str, Any]) -> tuple:
    """(count, first day) while members have had no price for two sessions or more (one can be a trading halt)."""
    run = []
    for day in sorted(history or {}, reverse=True):
        count = int((history[day].get("coverage") or {}).get("missingPriceCount") or 0)
        if not count:
            break
        run.append((day, count))
    return (min(count for _, count in run[:2]), run[-1][0]) if len(run) >= 2 else (0, None)


def note(*, history: Mapping[str, Any], identities: Mapping[str, str], factor_changes: Any, constituent_changes: Any,
         splits: Optional[Mapping[str, Any]], members: Iterable[str], factors: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
    """What is not entered as of the newest session, or None. `members` and `factors` are that day's."""
    if not history:
        return None
    changes = missing_changes(history=history, identities=identities, factor_changes=factor_changes,
                              constituent_changes=constituent_changes, splits=splits)
    unknown = sorted(set(members) - set(factors))
    unpriced, unpriced_since = members_without_price(history)
    if not (changes or unknown or unpriced):
        return None
    # The first day of each reason, so the same gap keeps the same date until it is entered.
    joined = [str(row.get("effective")) for row in (constituent_changes or {}).get("rows") or ()
              if set(unknown) & set(row.get("added") or ()) and str(row.get("effective")) <= max(history)]
    since = [row["date"] for row in changes] + ([max(joined)] if joined else []) + ([unpriced_since] if unpriced else [])
    # A missing factor moves the divisor every later day too: the first day and the marked splits are enough.
    told = [row for row in changes if row["splitCodes"] or row is changes[-1]]
    return {"since": min(since) if since else max(history), "through": max(history), "changes": told,
            "changeCount": len(changes),
            "membersWithoutFactor": unknown, "membersWithoutPrice": unpriced}
