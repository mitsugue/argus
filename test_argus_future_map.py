import copy
import json

import pytest

import argus_future_map as f
import scanner

DOC = {"schema": "future_map.v1", "updatedAt": "2026-10-04T21:00:00+09:00",
       "status": {"position": "天井圏", "nextAlert": {"date": "2026-10-14", "label": "米CPI"},
                  "nextBottom": {"date": "2026-10-30", "label": "10/30ごろ"}},
       "rows": [
           {"id": "a", "periodLabel": "10/1〜10/10", "start": "2026-10-01", "end": "2026-10-10",
            "view": "天井。上がっても7万円前後まで", "reason": None, "alt": None,
            "level": {"low": 69700, "high": 72000}, "tag": "売り時", "agree": 2, "sources": ["src_a", "src_b"],
            "emphasis": False, "changed": None, "result": None},
           {"id": "b", "periodLabel": "12/25前後", "start": "2026-12-21", "end": "2026-12-28",
            "view": "クリスマスが底", "reason": None, "alt": "年末に向けて上がる", "level": None, "tag": "大底",
            "agree": 1, "sources": ["src_a"], "emphasis": True, "changed": None, "result": None},
           {"id": "c", "periodLabel": "9/1〜9/5", "start": "2026-09-01", "end": "2026-09-05",
            "view": "古い行", "reason": None, "alt": None, "level": None, "tag": "―", "agree": 0,
            "sources": [], "emphasis": False, "changed": None, "result": "missed"}],
       "record": {"scored": 1, "reached": 0}}


def test_public_form_drops_the_sources_and_keeps_the_seven_tags():
    public = f.validate(DOC)
    assert "src_a" not in json.dumps(public) and "sources" not in public["rows"][0]
    assert [r["tone"] for r in public["rows"]] == ["grey", "red", "green"]
    assert public["argusValidated"] is False and public["actionAuthority"] is False
    for bad in ({"tag": "買い"}, {"view": "x" * 41}, {"start": "2026-10-11"}, {"agree": -1}, {"result": "maybe"}):
        doc = copy.deepcopy(DOC); doc["rows"][0].update(bad)
        with pytest.raises(f.FutureMapError):
            f.validate(doc)


def test_display_marks_the_current_row_and_drops_rows_two_weeks_past():
    view = f.for_display(f.validate(DOC), "2026-10-04")
    assert [r["id"] for r in view["rows"]] == ["a", "b"]           # 9/5 is more than 14 days past
    assert [r["isNow"] for r in view["rows"]] == [True, False]
    later = f.for_display(f.validate(DOC), "2026-10-20")              # between rows: the next one is "now"
    assert [r["isNow"] for r in later["rows"]] == [False, True] and later["rows"][0]["past"] is True


# The shape of the 10/23 table (periods only; neutral words): overlapping
# periods, two ended rows inside the old window, and three long periods.
SHAPE = [("p01", "2026-10-01", "2026-10-10"), ("p02", "2026-10-06", "2026-10-16"), ("p03", "2026-10-12", "2026-10-16"),
         ("p04", "2026-10-13", "2026-10-31"), ("p05", "2026-10-14", "2026-10-20"), ("p06", "2026-10-16", "2026-10-22"),
         ("long1", "2026-10-16", "2027-10-15"), ("p07", "2026-10-19", "2026-10-30"), ("long2", "2026-10-19", "2026-12-30"),
         ("p08", "2026-10-27", "2026-10-28"), ("p09", "2026-10-27", "2026-11-04"), ("p10", "2026-11-03", "2026-11-10"),
         ("p11", "2026-11-06", "2026-11-13"), ("p12", "2026-11-19", "2026-11-26"), ("p13", "2026-12-01", "2026-12-24"),
         ("p14", "2026-12-18", "2026-12-30"), ("p15", "2027-01-01", "2027-01-31"), ("long3", "2027-07-01", "2027-08-31")]


def _shaped():
    rows = [{"id": i, "periodLabel": i, "start": a, "end": b, "view": f"見立て{i}", "reason": None, "alt": None,
             "level": None, "tag": "注意", "agree": 1, "sources": [], "emphasis": False, "changed": None, "result": None}
            for i, a, b in SHAPE]
    return f.validate({**DOC, "rows": rows})


def _marks(today):
    view = f.for_display(_shaped(), today)
    return [r["id"] for r in view["rows"] if r["isNow"]], view["leadIds"], view["outlookIds"], view


def test_now_is_the_shortest_row_containing_today_and_the_first_rows_have_not_ended():
    now, lead, outlook, view = _marks("2026-10-23")
    # Before: the first row containing today (p04, 10/13-10/31) was "now" and two ended rows followed.
    # Owner 2026-10-23: p04 is still in its period, so it stays on top; "now" is the shorter p07.
    assert now == ["p07"] and lead == ["p04", "p07", "p08", "p09"]
    assert outlook == ["long2", "long1"]                              # long views: started, nearest end first
    rows = {r["id"]: r for r in view["rows"]}
    assert rows["p05"]["past"] and rows["p06"]["past"] and not set(lead) & {"p05", "p06"}
    assert "p05" in rows and "p01" in rows                         # ended rows stay for "show all" (14 days)
    assert [r["id"] for r in view["rows"] if r["long"]] == ["long1", "long2", "long3"]
    for day, expected_now, expected_lead in (
            ("2026-10-31", "p09", ["p04", "p09", "p10", "p11"]),       # p04 ends today (still listed) but p09 is shorter
            ("2026-11-15", "p12", ["p12", "p13", "p14", "p15"]),       # only long rows contain today: the next row
            ("2026-12-26", "p14", ["p14", "p15"])):
        now, lead, outlook, view = _marks(day)
        assert now == [expected_now] and lead == expected_lead, day
        assert outlook == ["long2", "long1"] and "long1" not in now, day
        assert all(not r["past"] for r in view["rows"] if r["id"] in lead), day


def test_ties_take_the_later_start_and_only_long_rows_fall_back_to_a_long_now():
    rows = [{"id": i, "periodLabel": i, "start": a, "end": b, "view": i, "tag": "―", "agree": 0}
            for i, a, b in (("x", "2026-10-01", "2026-10-11"), ("y", "2026-10-05", "2026-10-15"),
                            ("z", "2026-09-01", "2027-09-01"))]
    view = f.for_display(f.validate({**DOC, "rows": rows}), "2026-10-07")
    assert [r["id"] for r in view["rows"] if r["isNow"]] == ["y"] and view["leadIds"] == ["x", "y"]
    late = f.for_display(f.validate({**DOC, "rows": rows}), "2026-11-01")
    assert [r["id"] for r in late["rows"] if r["isNow"]] == ["z"]
    assert late["leadIds"] == [] and late["outlookIds"] == ["z"]
    assert f.LONG_DAYS == 45 and f.LEAD_ROWS == 4 and f.OUTLOOK_ROWS == 2 and f.KEEP_PAST_DAYS == 14


def test_the_latest_white_line_stays_whole_even_when_every_point_is_past():
    def row(i, a, b, reason, price=60000):
        return {"id": i, "periodLabel": i, "start": a, "end": b, "view": i, "tag": "底", "agree": 1,
                "level": {"low": price, "high": price}, "reason": reason}
    line = "12/2の動画の線"
    rows = [row("fm-line-2026-10-26", "2026-10-23", "2026-10-29", line),
            row("fm-line-2026-11-17", "2026-11-14", "2026-11-20", line),
            row("fm-line-2026-11-26", "2026-11-23", "2026-11-29", line),
            row("fm-line-2026-09-01", "2026-08-29", "2026-09-04", "9/1の動画の線"),
            row("plain-old", "2026-10-23", "2026-10-29", line)]
    for today in ("2026-11-22", "2026-12-02", "2027-03-01"):
        view = f.for_display(f.validate({**DOC, "rows": rows}), today)
        assert sorted(r["id"] for r in view["rows"]) == ["fm-line-2026-10-26", "fm-line-2026-11-17", "fm-line-2026-11-26"], today


def test_display_marks_leave_registration_and_scoring_unchanged():
    import argus_future_map_scoring as scoring
    public = _shaped()
    before = json.dumps(public, sort_keys=True)
    ids = {r["id"]: scoring.record_id(r) for r in public["rows"]}
    for day in ("2026-10-23", "2026-10-31", "2026-12-26"):
        view = f.for_display(public, day)
        assert all(scoring.record_id(r) == ids[r["id"]] for r in view["rows"])
    assert json.dumps(public, sort_keys=True) == before                # the validated document is not touched


def test_refresh_reads_the_private_store_once_per_change_and_the_route_never_fetches(monkeypatch, tmp_path):
    calls = []

    class Remote:
        def get(self, path):
            calls.append(path)
            return json.dumps(DOC).encode(), "sha-1"

    monkeypatch.setattr(scanner, "_level_map_remote", lambda: Remote())
    monkeypatch.setattr(scanner, "_future_map_path", lambda: str(tmp_path / "future_map.json"))
    monkeypatch.setattr(scanner, "_FUTURE_MAP", {"loaded": False, "public": None, "sha": None, "lastAttemptAt": None,
                                                 "lastError": None, "lastChangedAt": None})
    scanner._future_map_refresh()
    assert scanner._FUTURE_MAP["public"]["status"]["position"] == "天井圏"
    changed = scanner._FUTURE_MAP["lastChangedAt"]
    scanner._future_map_refresh()                                     # same sha: content-change clock stays fixed
    assert scanner._FUTURE_MAP["lastChangedAt"] == changed
    assert json.loads((tmp_path / "future_map.json").read_text())["remoteSha"] == "sha-1"
    before = len(calls)
    body = scanner.app.test_client().get("/api/argus/future-map").get_json()
    assert body["availability"] == "AVAILABLE" and "remoteSha" not in body and len(calls) == before
    assert body["status"]["position"] == "天井圏" and body["status"]["nextAlert"]["label"] == "米CPI"
    assert "src_a" not in json.dumps(body)


def _fresh_state(monkeypatch, tmp_path, version):
    class Remote:
        def get(self, path):
            assert path == f.REMOTE_PATH
            version["reads"] = version.get("reads", 0) + 1
            return json.dumps(version["doc"]).encode(), version["sha"]

    monkeypatch.setattr(scanner, "_level_map_remote", lambda: Remote())
    monkeypatch.setattr(scanner, "_future_map_path", lambda: str(tmp_path / "future_map.json"))
    monkeypatch.setattr(scanner, "_FUTURE_MAP", {"loaded": False, "public": None, "sha": None, "lastAttemptAt": None,
                                                 "lastError": None, "lastChangedAt": None, "lastReadOkAt": None, "lastTrigger": None})
    monkeypatch.setattr(scanner, "_FUTURE_MAP_FALLBACK", {"lastDay": None, "lastDecision": None, "emptyRetryAt": None})


def test_notification_reads_once_through_the_existing_collection_route(monkeypatch, tmp_path):
    version = {"sha": "sha-1", "doc": DOC}
    _fresh_state(monkeypatch, tmp_path, version)
    monkeypatch.setattr(scanner, "_ARGUS_ADMIN_TOKEN", "tok")
    heavy = []
    monkeypatch.setattr(scanner, "_collect_institutional_intel_and_warm", lambda: heavy.append(1) or {})
    monkeypatch.setattr(scanner, "_intel_collect_tracked", lambda *a, **k: (heavy.append(1) or {}, 200))
    client = scanner.app.test_client()
    url = "/api/argus/institutional-intelligence/collect"
    denied = client.post(url, json={"only": "future_map"})
    assert denied.status_code in (401, 403) and version.get("reads", 0) == 0
    response = client.post(url, json={"only": "future_map"}, headers={"X-ARGUS-ADMIN-TOKEN": "tok"})
    body = response.get_json()
    assert response.status_code == 200 and body["ok"] is True and body["only"] == "future_map"
    assert body["availability"] == "AVAILABLE" and body["sha"] == "sha-1" and body["lastError"] is None
    assert body["lastTrigger"] == "notification" and body["lastReadOkAt"] and body["lastChangedAt"]
    assert version["reads"] == 1 and body["rows"] == 3 and heavy == []         # nothing else of the collection ran
    # The writer stores a new version and notifies again (query form): shown at once.
    version.update(sha="sha-2", doc={**DOC, "status": {**DOC["status"], "position": "下落局面"}})
    body = client.post(url + "?only=future_map", headers={"X-ARGUS-ADMIN-TOKEN": "tok"}).get_json()
    assert body["sha"] == "sha-2" and version["reads"] == 2 and heavy == []
    shown = client.get("/api/argus/future-map").get_json()
    assert shown["status"]["position"] == "下落局面" and version["reads"] == 2   # the public read never fetches
    assert "src_a" not in json.dumps(body) + json.dumps(shown)


def test_a_failed_notification_read_is_reported_as_a_failure(monkeypatch, tmp_path):
    version = {"sha": "sha-1", "doc": {**DOC, "schema": "wrong"}}
    _fresh_state(monkeypatch, tmp_path, version)
    monkeypatch.setattr(scanner, "_ARGUS_ADMIN_TOKEN", "tok")
    response = scanner.app.test_client().post("/api/argus/institutional-intelligence/collect",
                                              json={"only": "future_map"}, headers={"X-ARGUS-ADMIN-TOKEN": "tok"})
    assert response.status_code == 502 and response.get_json()["ok"] is False


def test_fallback_reads_once_at_six_only_when_nothing_was_read_since_midnight(monkeypatch, tmp_path):
    from datetime import datetime
    version = {"sha": "sha-1", "doc": DOC}
    _fresh_state(monkeypatch, tmp_path, version)
    jst = scanner.TZ_JST
    scanner._future_map_refresh()                                    # a version exists (read the day before)
    version["reads"] = 0
    monkeypatch.setattr(scanner, "_ai_now_iso", lambda: "2026-10-05T15:01:00Z")   # 10/6 00:01 JST: notified
    scanner._future_map_refresh()
    assert version["reads"] == 1
    assert scanner._future_map_fallback_tick(jst.localize(datetime(2026, 10, 6, 5, 59))) is None
    assert scanner._future_map_fallback_tick(jst.localize(datetime(2026, 10, 6, 6, 0))) == "skipped_already_read"
    assert version["reads"] == 1
    assert scanner._future_map_fallback_tick(jst.localize(datetime(2026, 10, 6, 6, 30))) is None   # once a day
    # Next day: no notification arrived since 00:00 JST, so the fallback reads once.
    assert scanner._future_map_fallback_tick(jst.localize(datetime(2026, 10, 7, 6, 0))) == "read"
    assert version["reads"] == 2
    assert scanner._future_map_fallback_tick(jst.localize(datetime(2026, 10, 7, 9, 0))) is None and version["reads"] == 2


def test_collection_warms_no_longer_read_the_store_and_the_scheduler_runs_the_fallback():
    import inspect
    source = inspect.getsource(scanner)
    warm = source[source.index("        _level_map_warm(nikkei_rows)\n"):][:400]
    assert "_future_map_refresh" not in warm
    assert "_future_map_fallback_tick" in inspect.getsource(scanner.run_scheduler)
    assert "_future_map_refresh" not in inspect.getsource(scanner.run_scheduler)


def test_the_existing_collection_workflow_carries_the_notification():
    src = open(".github/workflows/caos-scan.yml", encoding="utf-8").read()
    job = src.split("\n  future-map:\n", 1)[1].split("\n  result:\n", 1)[0]
    assert "if: github.event_name == 'workflow_dispatch' && inputs.only == 'future_map'" in job
    assert "/api/argus/institutional-intelligence/collect" in job and '{"only":"future_map"}' in job
    assert 'd.get("ok") is True' in job and "exit 1" in job                  # a failed read fails the run
    assert "secrets.ARGUS_ADMIN_TOKEN" in job and "echo \"$ARGUS_ADMIN_TOKEN" not in job
    import os
    assert not os.path.exists(".github/workflows/future-map-refresh.yml")


def test_new_sources_stay_hidden_and_the_row_cap_is_eighty():
    # 2026-12-20 (owner): four more sources (src_d..src_g) join; the public form
    # still drops every source symbol, and up to 80 rows are accepted.
    doc = copy.deepcopy(DOC)
    doc["rows"][0]["sources"] = ["src_d", "src_e", "src_f", "src_g"]
    assert "src_" not in json.dumps(f.validate(doc))
    base = doc["rows"][2]
    many = copy.deepcopy(DOC)
    many["rows"] = [dict(base, id="r%02d" % i) for i in range(f.MAX_ROWS)]
    assert f.MAX_ROWS == 80 and len(f.validate(many)["rows"]) == 80
    many["rows"].append(dict(base, id="over"))
    with pytest.raises(f.FutureMapError):
        f.validate(many)


def test_price_notes_are_listed_apart_from_the_rows_and_validated():
    # 2026-12-27 (owner): prices named by the external views are drawn on the
    # chart, but never joined with the video's line (rows[].level).
    assert f.validate(DOC)["priceNotes"] == []                      # a table without them stays valid
    note = {"id": "n1", "start": "2027-01-01", "end": "2027-02-28", "low": 70000, "high": 70000,
            "label": "近づくと売られる", "sources": ["src_d"]}
    early = dict(note, id="n0", start="2026-12-15", low=61609, high=62000, label="抜ければ底入れ")
    doc = {**copy.deepcopy(DOC), "priceNotes": [note, early]}
    public = f.validate(doc)
    assert [n["id"] for n in public["priceNotes"]] == ["n0", "n1"] and "src_" not in json.dumps(public)
    assert public["priceNotes"][0] == {"id": "n0", "start": "2026-12-15", "end": "2027-02-28", "low": 61609.0,
                                       "high": 62000.0, "label": "抜ければ底入れ"}
    assert public["rows"] == f.validate(DOC)["rows"]
    assert f.for_display(public, "2026-12-28")["priceNotes"] == public["priceNotes"]
    for bad in ({"low": 0}, {"low": 71000}, {"high": float("inf")}, {"low": True}, {"end": "2026-12-01"},
                {"label": ""}, {"label": "あ" * (f.MAX_NOTE_TEXT + 1)}, {"start": "1月"}, {"id": 3}):
        with pytest.raises(f.FutureMapError):
            f.validate({**doc, "priceNotes": [dict(note, **bad)]})
    for bad in ({}, "x", [note, note], [dict(note, id="n%d" % i) for i in range(f.MAX_NOTES + 1)]):
        with pytest.raises(f.FutureMapError):
            f.validate({**doc, "priceNotes": bad})


def test_word_lines_are_kept_apart_and_validated():
    # 2026-12-31 (owner): spoken views become lines, one per differing view.
    assert f.validate(DOC)["wordLines"] == []
    point = {"date": "2027-01-15", "price": 62188, "low": 60000, "high": 64000, "said": True, "label": "ここが天井"}
    later = dict(point, date="2027-03-31", price=61000, said=False, label=None)
    line = {"id": "w1", "label": "3人の見方", "sources": ["src_a", "src_c"], "points": [point, later]}
    doc = {**copy.deepcopy(DOC), "wordLines": [line]}
    public = f.validate(doc)
    assert "src_" not in json.dumps(public) and public["rows"] == f.validate(DOC)["rows"]
    assert public["wordLines"] == [{"id": "w1", "label": "3人の見方", "points": [
        {"date": "2027-01-15", "price": 62188.0, "low": 60000.0, "high": 64000.0, "said": True, "label": "ここが天井"},
        {"date": "2027-03-31", "price": 61000.0, "low": 60000.0, "high": 64000.0, "said": False, "label": None}]}]
    assert f.for_display(public, "2027-01-01")["wordLines"] == public["wordLines"]
    for bad in ({"price": 0}, {"low": 63000}, {"high": float("inf")}, {"said": 1}, {"date": "1月"},
                {"label": "あ" * (f.MAX_NOTE_TEXT + 1)}, {"date": "2027-04-01"}):
        with pytest.raises(f.FutureMapError):
            f.validate({**doc, "wordLines": [dict(line, points=[dict(point, **bad), later])]})
    for bad in ({}, [line, line], [dict(line, points=[])], [dict(line, label="")],
                [dict(line, id="w%d" % i) for i in range(f.MAX_WORD_LINES + 1)]):
        with pytest.raises(f.FutureMapError):
            f.validate({**doc, "wordLines": bad})
