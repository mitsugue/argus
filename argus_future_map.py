"""FUTURE MAP: a list of external views of the Nikkei's coming weeks (2026-10-04).

The research side writes one document (future_map.v1) to the existing
private store; the app validates it and shows it. It is not ARGUS's judgment:
no probability, no trading decision, BUY stays disabled. The sources are
neutral symbols and are not served. Rows whose end passed more than two
weeks ago are dropped from display; ended rows are shown only behind "show
all", and long-period rows are kept apart as a one-line long view.
Pure: no network, no clock.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, Mapping, Optional

SCHEMA = "future_map.v1"
PUBLIC_SCHEMA = "argus-future-map-public-v1"
REMOTE_PATH = "market-analysis/v1/future-map/current.json"
TAGS = ("売り時", "急落", "下落", "戻り", "注意", "底", "大底", "―")
TAG_TONE = {"売り時": "red", "急落": "red", "下落": "red", "戻り": "amber", "注意": "amber",
            "底": "green", "大底": "green", "―": "grey"}
MAX_ROWS = 80          # 2026-12-20: 出どころを4つ足すため(owner)
MAX_TEXT = 40
MAX_NOTES = 12         # price notes on the chart (owner 2026-12-27)
MAX_NOTE_TEXT = 14
MAX_WORD_LINES = 4     # lines drawn from spoken views (owner 2026-12-31)
MAX_WORD_POINTS = 12
KEEP_PAST_DAYS = 14
LEAD_ROWS = 4          # rows shown first
LONG_DAYS = 45         # a longer period is a long view, not one of the first rows
OUTLOOK_ROWS = 2       # long views shown under the first rows


class FutureMapError(ValueError):
    pass


def _day(value: Any, field: str) -> str:
    text = str(value or "")
    try:
        date.fromisoformat(text)
    except ValueError:
        raise FutureMapError(f"{field}_date_invalid") from None
    return text


def _text(value: Any, field: str, *, required: bool = False) -> Optional[str]:
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_TEXT:
        raise FutureMapError(f"{field}_text_invalid")
    return value.strip()


def _price_notes(value: Any) -> List[Dict[str, Any]]:
    """Prices named by the external views, drawn apart from the video's lines.

    2026-12-27 (owner): the chart joins the priced rows as the video's line, so
    a price said in words is kept out of `rows[].level` and listed here. Each is
    a condition or a guide ("if it breaks above"), never a target or a signal.
    """
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_NOTES:
        raise FutureMapError("price_notes_invalid")
    out, seen = [], set()
    for note in value:
        if not isinstance(note, Mapping) or not isinstance(note.get("id"), str) or note["id"] in seen:
            raise FutureMapError("price_note_id_invalid")
        seen.add(note["id"])
        start, end = _day(note.get("start"), "price_note_start"), _day(note.get("end"), "price_note_end")
        if end < start:
            raise FutureMapError("price_note_period_invalid")
        low, high = note.get("low"), note.get("high")
        if not all(type(v) in (int, float) and 0 < v < float("inf") for v in (low, high)) or low > high:
            raise FutureMapError("price_note_level_invalid")
        label = _text(note.get("label"), "price_note_label", required=True)
        if len(label) > MAX_NOTE_TEXT:
            raise FutureMapError("price_note_label_text_invalid")
        out.append({"id": note["id"], "start": start, "end": end, "low": float(low), "high": float(high), "label": label})
    return sorted(out, key=lambda n: (n["start"], n["end"], n["id"]))


def _word_lines(value: Any) -> List[Dict[str, Any]]:
    """Spoken views as lines, apart from the lines drawn in the videos.

    2026-12-31 (owner): the words under the chart ("easy to fall in Feb-Mar")
    are drawn as the Nikkei's coming path, one line per differing view. A point
    is `said` when its price was named; otherwise only the direction was said
    and the height is a guide from past moves of the same length.
    """
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > MAX_WORD_LINES:
        raise FutureMapError("word_lines_invalid")
    out, seen = [], set()
    for item in value:
        if not isinstance(item, Mapping) or not isinstance(item.get("id"), str) or item["id"] in seen:
            raise FutureMapError("word_line_id_invalid")
        seen.add(item["id"])
        points = item.get("points")
        if not isinstance(points, list) or not 1 <= len(points) <= MAX_WORD_POINTS:
            raise FutureMapError("word_line_points_invalid")
        out_points: List[Dict[str, Any]] = []
        for point in points:
            if not isinstance(point, Mapping) or not isinstance(point.get("said"), bool):
                raise FutureMapError("word_line_point_invalid")
            day = _day(point.get("date"), "word_line_point")
            if out_points and day <= out_points[-1]["date"]:
                raise FutureMapError("word_line_order_invalid")
            price, low, high = (point.get(k) for k in ("price", "low", "high"))
            if not all(type(v) in (int, float) and 0 < v < float("inf") for v in (price, low, high)) or not low <= price <= high:
                raise FutureMapError("word_line_price_invalid")
            out_points.append({"date": day, "price": float(price), "low": float(low), "high": float(high),
                               "said": point["said"], "label": _text(point.get("label"), "word_line_point_label")})
        label = _text(item.get("label"), "word_line_label", required=True)
        if any(len(text or "") > MAX_NOTE_TEXT for text in (label, *(p["label"] for p in out_points))):
            raise FutureMapError("word_line_label_text_invalid")
        out.append({"id": item["id"], "label": label, "points": out_points})
    return out


def validate(doc: Mapping[str, Any]) -> Dict[str, Any]:
    """The public form of a future_map.v1 document (sources removed), or FutureMapError."""
    if not isinstance(doc, Mapping) or doc.get("schema") != SCHEMA:
        raise FutureMapError("schema_invalid")
    rows = doc.get("rows")
    if not isinstance(rows, list) or not rows or len(rows) > MAX_ROWS:
        raise FutureMapError("rows_invalid")
    status = doc.get("status") or {}
    out_rows, seen = [], set()
    for row in rows:
        if not isinstance(row, Mapping) or not isinstance(row.get("id"), str) or row["id"] in seen:
            raise FutureMapError("row_id_invalid")
        seen.add(row["id"])
        tag = row.get("tag")
        if tag not in TAGS:
            raise FutureMapError("tag_invalid")
        start, end = _day(row.get("start"), "start"), _day(row.get("end"), "end")
        if end < start:
            raise FutureMapError("period_invalid")
        level = row.get("level")
        if level is not None:
            if not isinstance(level, Mapping) or not all(isinstance(level.get(k), (int, float)) and level.get(k) > 0
                                                         for k in ("low", "high")) or level["low"] > level["high"]:
                raise FutureMapError("level_invalid")
            level = {"low": float(level["low"]), "high": float(level["high"])}
        agree = row.get("agree")
        if isinstance(agree, bool) or not isinstance(agree, int) or not 0 <= agree <= 9:
            raise FutureMapError("agree_invalid")
        result = row.get("result")
        if result not in (None, "reached", "missed"):
            raise FutureMapError("result_invalid")
        out_rows.append({
            "id": row["id"], "periodLabel": _text(row.get("periodLabel"), "periodLabel", required=True),
            "start": start, "end": end, "view": _text(row.get("view"), "view", required=True),
            "reason": _text(row.get("reason"), "reason"), "alt": _text(row.get("alt"), "alt"),
            "level": level, "tag": tag, "tone": TAG_TONE[tag], "agree": agree,
            "emphasis": bool(row.get("emphasis")), "changed": row.get("changed") is not None,
            "result": result})
    next_alert, next_bottom = status.get("nextAlert") or {}, status.get("nextBottom") or {}
    record = doc.get("record") or {}
    scored, reached = record.get("scored", 0), record.get("reached", 0)
    if not all(isinstance(v, int) and not isinstance(v, bool) and v >= 0 for v in (scored, reached)) or reached > scored:
        raise FutureMapError("record_invalid")
    return {
        "schemaVersion": PUBLIC_SCHEMA, "updatedAt": str(doc.get("updatedAt") or "")[:40],
        "status": {
            "position": _text(status.get("position"), "position", required=True),
            "nextAlert": {"date": _day(next_alert.get("date"), "nextAlert"),
                          "label": _text(next_alert.get("label"), "nextAlertLabel", required=True)},
            "nextBottom": {"date": _day(next_bottom.get("date"), "nextBottom"),
                           "label": _text(next_bottom.get("label"), "nextBottomLabel", required=True)}},
        "rows": sorted(out_rows, key=lambda r: (r["start"], r["end"])),
        "priceNotes": _price_notes(doc.get("priceNotes")),
        "wordLines": _word_lines(doc.get("wordLines")),
        "record": {"scored": scored, "reached": reached},
        "externalViewsOnly": True, "argusValidated": False, "actionAuthority": False}


def _days(row: Mapping[str, Any]) -> int:
    return (date.fromisoformat(row["end"]) - date.fromisoformat(row["start"])).days


def for_display(public: Mapping[str, Any], today: str) -> Dict[str, Any]:
    """Rows still to show on `today`, marked for the card (2026-10-23 owner rule).

    isNow: among the rows containing today, the shortest one (on a tie, the
    later start); when none contains today, the next one to start. Long rows
    (more than LONG_DAYS) are not "now" while a shorter row is available.
    leadIds: the first LEAD_ROWS rows not yet ended and not long, in start
    order, so a row still in its period comes first even when it started
    before the isNow row (owner 2026-10-23: rows still in period stay on top). outlookIds: up to OUTLOOK_ROWS long rows not
    yet ended (already started first, then nearest end), shown in one line
    under the lead rows. Ended rows stay only behind "show all" until
    KEEP_PAST_DAYS. Display only: registration and scoring read the
    validated document, not these marks.
    """
    cutoff = (date.fromisoformat(today) - timedelta(days=KEEP_PAST_DAYS)).isoformat()
    # 動画の白線(id が fm-line-・同じ reason)は、いちばん新しい線を、未来の点が無くなっても全部残す
    # (2026-11-22 オーナー「この白い線を常に再現しろ」。チャートが番号の最初から全体を結んで描く)。
    all_rows = public.get("rows") or []
    line_rows = [r for r in all_rows if str(r.get("id", "")).startswith("fm-line-") and r.get("reason")]
    latest_line = max(line_rows, key=lambda r: (r["end"], r["start"]))["reason"] if line_rows else None
    rows = [dict(r) for r in all_rows
            if r["end"] >= cutoff or (latest_line and str(r.get("id", "")).startswith("fm-line-")
                                      and r.get("reason") == latest_line)]
    for row in rows:
        row["past"] = row["end"] < today
        row["long"] = _days(row) > LONG_DAYS

    def pick(pool):
        containing = [r for r in pool if r["start"] <= today <= r["end"]]
        if containing:
            return min(containing, key=lambda r: (_days(r), -date.fromisoformat(r["start"]).toordinal()))
        return next((r for r in pool if r["start"] > today), None)

    current = pick([r for r in rows if not r["long"]]) or pick(rows)
    now_id = current["id"] if current else None
    lead = [r["id"] for r in rows if not r["past"] and not r["long"]][:LEAD_ROWS]
    outlook = [r["id"] for r in sorted((r for r in rows if r["long"] and not r["past"]),
                                       key=lambda r: (r["start"] > today, r["end"], r["start"]))][:OUTLOOK_ROWS]
    for row in rows:
        row["isNow"] = row["id"] == now_id
    return {**public, "rows": rows, "today": today, "leadIds": lead, "outlookIds": outlook}
