"""Announced factor changes on top of the month-end weight table (2026-12-28)."""
import copy
import json

import jp_index_contribution as ic
import jp_index_factor_changes as fc
import jp_market_level_map as level_map

PATH = "ops/calendar/nikkei225_factor_changes.json"
TABLE_DAY = "2026-08-31"


def announced():
    document = fc.load(PATH)
    assert document is not None
    return document


def test_the_announced_changes_are_complete_and_splits_keep_the_ratio_whole():
    rows = announced()["rows"]
    for row in rows:
        if row["kind"] == "SPLIT":
            ratio = row["to"] / row["from"]
            assert abs(ratio - round(ratio)) < 1e-9 and ratio >= 2, row
    by_code = {row["code"]: (row["effective"], row["to"]) for row in rows}
    assert by_code["8035"] == ("2026-09-29", 15.0) and by_code["6857"] == ("2026-10-01", 6.4)
    assert by_code["6861"] == ("2026-11-19", 0.5) and by_code["6305"] == ("2026-12-29", 3.0)
    # Every member that joined after the table has an announced factor.
    with open("ops/calendar/nikkei225_constituent_changes.json", encoding="utf-8") as handle:
        joined = {code for row in json.load(handle)["rows"] if row["effective"] > TABLE_DAY for code in row["added"]}
    assert joined == {row["code"] for row in rows if row["kind"] == "ADDED"}


def test_a_broken_document_is_refused_as_a_whole(tmp_path):
    good = announced()
    for change in ({"to": 0}, {"to": True}, {"kind": "OTHER"}, {"source": "none"}, {"code": "80350"}, {"from": None}):
        bad = copy.deepcopy(good)
        bad["rows"][0].update(change)
        assert not fc.valid(bad), change
    twice = copy.deepcopy(good)
    twice["rows"].append(dict(twice["rows"][0]))
    assert not fc.valid(twice) and not fc.valid({}) and not fc.valid(None)
    path = tmp_path / "broken.json"
    path.write_text("{", encoding="utf-8")
    assert fc.load(str(path)) is None and fc.load(str(tmp_path / "missing.json")) is None


def test_only_changes_after_the_table_and_up_to_the_day_are_applied():
    changes, base, members = announced(), {"8035": 3.0, "6861": 0.1, "6305": 1.0, "4902": 1.0}, ["8035", "6861", "6305", "5016"]
    on = lambda day, as_of=TABLE_DAY, table=base: fc.factors_on(day, table, as_of, changes, members)
    assert on("2026-09-28") == {"8035": 3.0, "6861": 0.1, "6305": 1.0}            # 5016 has not joined: no factor
    assert on("2026-11-18") == {"8035": 15.0, "6861": 0.1, "6305": 1.0, "5016": 1.0}
    assert on("2026-11-19")["6861"] == 0.5 and on("2026-12-28")["6305"] == 1.0 and on("2026-12-29")["6305"] == 3.0
    # A newer table already contains the earlier changes: they are not applied twice.
    newer = {"8035": 15.0, "6861": 0.5, "6305": 1.0, "5016": 1.0}
    assert on("2026-12-28", "2026-11-30", newer) == newer and on("2026-12-29", "2026-11-30", newer)["6305"] == 3.0
    assert on("2026-12-29", table=base) != on("2026-12-28", table=base)
    assert fc.factors_on("2026-12-28", base, TABLE_DAY, None, ["8035"]) == {"8035": 3.0}
    assert fc.latest_applied("2026-12-28", TABLE_DAY, changes) == "2026-11-19"
    assert fc.latest_applied("2026-09-01", TABLE_DAY, changes) == TABLE_DAY


def test_the_identity_moves_only_with_the_factors():
    assert fc.identity({"1": 1.0, "2": 0.5}) == fc.identity({"2": 0.5, "1": 1}) != fc.identity({"1": 1.0, "2": 0.6})


# Two members, divisor 2: A splits 1:3 on the end day.
CHANGES = {"rows": [{"effective": "2026-12-29", "code": "1111", "from": 1.0, "to": 3.0, "kind": "SPLIT"},
                    {"effective": "2027-01-05", "code": "2222", "from": 0.5, "to": 0.4, "kind": "CAP"}]}
BASE = {"1111": 1.0, "2222": 0.5}


def contribution(start, end, closes, index):
    on = lambda day: fc.factors_on(day, BASE, TABLE_DAY, CHANGES, BASE)
    return ic.period(start=start, end=end, members_start=BASE, members_end=BASE, closes=closes, index_close=index,
                     derived_factors=on(start), end_factors=on(end), split_codes=fc.splits_between(start, end, CHANGES))


def test_a_split_inside_the_period_is_not_a_price_fall():
    closes = {"2026-12-28": {"1111": 6000, "2222": 4000}, "2026-12-29": {"1111": 2020, "2222": 4000}}
    result = contribution("2026-12-28", "2026-12-29", closes, {"2026-12-28": 4000.0, "2026-12-29": 4030.0})
    assert result["status"] == "AVAILABLE" and result["estimate"] is False and result["residualPoints"] == 0
    assert result["top"][0] == {"code": "1111", "nameJa": None, "points": 30.0, "pricePct": 1.0}


def test_a_factor_change_that_moves_the_divisor_shows_no_member_values():
    closes = {"2027-01-04": {"1111": 2000, "2222": 4000}, "2027-01-05": {"1111": 2000, "2222": 4000}}
    result = contribution("2027-01-04", "2027-01-05", closes, {"2027-01-04": 4000.0, "2027-01-05": 4000.0})
    assert result["status"] == "UNAVAILABLE" and result["reason"] == "factor_or_divisor_changed" and "top" not in result


def test_the_member_count_stays_225_across_the_announced_changes():
    with open("ops/calendar/nikkei225_constituent_changes.json", encoding="utf-8") as handle:
        constituents = json.load(handle)
    joined, left = {"5016", "6525", "9697"}, {"4902", "543A", "7004"}
    base = {f"{n:04d}": 1.0 for n in range(222)} | {code: 1.0 for code in left}
    members = level_map.constituents_on("2026-12-28", base, TABLE_DAY, constituents)[0]
    factors = fc.factors_on("2026-12-28", base, TABLE_DAY, announced(), members)
    assert len(factors) == 225 and joined <= set(factors) and not left & set(factors)
