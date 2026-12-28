"""A Nikkei factor or member change that was never entered is noticed (2026-12-28)."""
import datetime
import json

import argus_web_push as push
import jp_index_factor_changes as fc
import jp_index_factor_watch as watch

CHANGES = {"schemaVersion": fc.SCHEMA, "sources": {"n": {}}, "rows": [
    {"effective": "2026-11-19", "code": "6861", "kind": "SPLIT", "from": 0.1, "to": 0.5, "source": "n"},
    {"effective": "2026-10-01", "code": "6857", "kind": "CAP", "from": 7.2, "to": 6.4, "source": "n"}]}
MEMBERS_CHANGED = {"rows": [{"effective": "2026-10-01", "removed": ["1"], "added": ["2"]}]}
DAYS = ("2026-11-17", "2026-11-18", "2026-11-19", "2026-11-20")


def history(values, days=DAYS, missing=0):
    return {day: {"impliedDivisor": value, "factorIdentity": "i", "coverage": {"missingPriceCount": missing}}
            for day, value in zip(days, values)}


def found(rows, changes=CHANGES, splits=None, identities=None):
    return watch.missing_changes(history=rows, identities=identities or {day: "i" for day in rows},
                                 factor_changes=changes, constituent_changes=MEMBERS_CHANGED, splits=splits)


def test_a_steady_divisor_says_nothing():
    # The largest real move in 60 sessions was 0.000016%.
    assert found(history((29.664357, 29.664361, 29.664356, 29.66436))) == []


def test_a_split_that_was_not_entered_is_found_with_its_code():
    rows = history((29.66436, 29.66436, 29.56, 29.56))
    assert found(rows, {"rows": []}, {"2026-11-19": {"6861": 0.2}}) == [{
        "date": "2026-11-19", "previousDate": "2026-11-18", "divisorChangePct": -0.351803, "splitCodes": ["6861"]}]
    # A change without a mark in the prices is found by the divisor alone.
    assert found(rows, {"rows": []})[0]["splitCodes"] == []
    # An entered split must leave the divisor unchanged, so a step beside it is still told.
    assert found(rows, CHANGES, {"2026-11-19": {"6861": 0.2}})[0]["splitCodes"] == []


def test_an_entered_cap_or_member_change_explains_its_own_day_only():
    days = ("2026-09-30", "2026-10-01", "2026-10-02", "2026-10-05")
    assert found(history((29.9, 29.66436, 29.66436, 29.66436), days)) == []
    assert [row["date"] for row in found(history((29.9, 29.66436, 29.6, 29.6), days))] == ["2026-10-02"]
    # A split left out on such a day is still told.
    assert found(history((29.9, 29.66436, 29.66436, 29.66436), days),
                 splits={"2026-10-01": {"7203": 0.5}})[0]["splitCodes"] == ["7203"]


def test_sessions_waiting_to_be_rebuilt_or_without_a_price_are_not_compared():
    rows = history((29.66436, 28.0, 29.66436, 29.66436))
    assert found(rows, identities={**{day: "i" for day in rows}, "2026-11-18": "new"}) == []
    rows["2026-11-18"]["coverage"]["missingPriceCount"] = 1
    assert found(rows) == []
    assert found({"2026-11-17": {}, "2026-11-18": None}) == []


def test_only_real_adjustments_of_members_count_as_splits():
    bars = {"6305": {"AdjFactor": 1 / 3}, "7203": {"AdjFactor": 1.0}, "9999": {"AdjFactor": 0.5},
            "6861": {"AdjFactor": None}, "8035": {"AdjFactor": True}}
    assert watch.splits_of_day(bars, ["6305", "7203", "6861", "8035", "4543"]) == {"6305": 1 / 3}


def test_the_note_covers_a_new_member_without_a_factor_and_a_member_that_left():
    def note(rows, members=("7203",), factors={"7203": 1.0}, changes=CHANGES):
        return watch.note(history=rows, identities={day: "i" for day in rows}, factor_changes=changes,
                          constituent_changes=MEMBERS_CHANGED, splits=None, members=members, factors=factors)
    steady = history((29.66436,) * 4)
    assert note(steady) is None and note({}) is None
    joined = note(steady, ("7203", "2"))
    assert joined["membersWithoutFactor"] == ["2"] and joined["since"] == "2026-10-01"  # the day it joined
    one = history((29.66436,) * 4)
    one["2026-11-20"]["coverage"]["missingPriceCount"] = 1
    assert note(one) is None                                   # one session: a halt, not a change
    drift = note(history((29.66436, 29.5, 29.6, 29.7)), changes={"rows": []})
    assert drift["since"] == "2026-11-18" and drift["changeCount"] == 3 and len(drift["changes"]) == 1
    gone = note(history((29.66436,) * 4, missing=1))
    assert gone["membersWithoutPrice"] == 1 and gone["since"] == "2026-11-17"  # the same date every day it lasts


def test_every_announced_change_since_september_would_have_been_told():
    announced = fc.load("ops/calendar/nikkei225_factor_changes.json")
    prices = {row["code"]: 5000.0 for row in announced["rows"]}
    index_sum = 1_740_000.0                                    # about 58,700 yen x 29.66
    for row in announced["rows"]:
        if row["kind"] == "ADDED":
            continue
        step = (row["to"] - row["from"]) * prices[row["code"]] / index_sum
        rows = history((29.66436, 29.66436, 29.66436 * (1 + step), 29.66436 * (1 + step)))
        assert len(found(rows, {"rows": []})) == 1, row


def _at(day, hour):
    return datetime.datetime.fromisoformat(f"{day}T{hour:02d}:10:00+09:00").timestamp()


def test_one_notice_in_the_daytime_and_again_after_seven_days():
    note = {"since": "2026-12-29", "through": "2026-12-29", "membersWithoutFactor": [], "membersWithoutPrice": 0,
            "changes": [{"date": "2026-12-29", "splitCodes": ["6305", "9104"]}]}
    names = {"6305": "日立建機", "9104": "商船三井"}
    first = push.nikkei_factor_proposals(note, _at("2026-12-29", 16), names)
    assert len(first) == 1 and first[0]["kind"] == "security"
    assert first[0]["title"] == "ARGUS 警報｜日経平均の係数の足し忘れ"
    assert "6305 日立建機、9104 商船三井" in first[0]["body"] and "日経の係数を足して" in first[0]["body"]
    keys = [push.nikkei_factor_proposals(note, _at(day, hour), names)[0]["key"]
            for day, hour in (("2026-12-29", 20), ("2027-01-04", 8), ("2027-01-05", 8))]
    assert keys[0] == keys[1] == first[0]["key"] != keys[2]
    assert push.nikkei_factor_proposals(note, _at("2026-12-29", 23)) == []
    assert push.nikkei_factor_proposals(note, _at("2026-12-30", 3)) == []
    assert push.nikkei_factor_proposals(None, _at("2026-12-29", 16)) == []
    assert push.nikkei_factor_proposals({"since": None}, _at("2026-12-29", 16)) == []


def test_the_notice_says_what_was_seen_when_no_company_is_known():
    base = {"since": "2026-12-29", "membersWithoutFactor": [], "membersWithoutPrice": 0, "changes": []}
    at = _at("2026-12-29", 16)
    moved = push.nikkei_factor_proposals({**base, "changes": [{"splitCodes": []}]}, at)[0]["body"]
    assert "計算が合わなくなりました" in moved
    assert "2日続けて無い銘柄が2つ" in push.nikkei_factor_proposals({**base, "membersWithoutPrice": 2}, at)[0]["body"]
    many = push.nikkei_factor_proposals({**base, "membersWithoutFactor": ["1", "2", "3", "4", "5"]}, at)[0]["body"]
    assert "ほか2銘柄" in many and len(json.dumps(many, ensure_ascii=False)) < 260
