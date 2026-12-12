from copy import deepcopy
import json
import pytest
import argus_macro_event_store as store
import argus_macro_event_analysis as analysis

A = "2026-09-11T12:35:00Z"
B = "2026-09-11T18:35:00Z"

def record(value, at):
    return {"eventId": "cpi-20260911", "eventCode": "CPI", "phase": "post_result",
            "eventDate": "2026-09-11", "eventTimeUtc": "2026-09-11T12:30:00Z",
            "updatedAt": at, "actual": {"available": True, "source": "BLS", "receivedAt": at,
            "releasedAt": None, "metrics": {"headlineCpiMoM": value, "referenceMonth": "2026-08"}},
            "pre": {"generatedAt": "2026-09-11T12:00:00Z", "argusScenarioJa": "条件付き見通し"}}

def test_old_result_and_explanation_survive_revision_roundtrip_without_mutation():
    first = record(0.3, A)
    first["post"] = {"generatedAt": A, "verdict": "miss", "answerCheckJa": "当初の見立ては外れ",
                     "actualRevisionId": store.actual_revision_id(first["actual"])}
    original = deepcopy(first)
    saved = store.merge_record(None, first, now_iso=A)
    revised = store.merge_record(saved, record(0.4, B), now_iso=B)
    assert first == original
    assert revised["actual"]["metrics"]["headlineCpiMoM"] == 0.4
    assert len(revised["resultRevisions"]) == 2
    assert revised["post"]["verdict"] == "not_scoreable"
    assert any(r["analysis"].get("verdict") == "miss" for r in revised["analysisRevisions"])
    back = store.restore_from_snapshot(json.loads(json.dumps(store.serialize_snapshot([revised], as_of=B))))
    assert back[revised["eventId"]] == revised
    assert saved["resultRevisions"][0] in revised["resultRevisions"]

def test_repeated_receipt_does_not_rewrite_original_or_duplicate_revision():
    saved = store.merge_record(None, record(0.3, A), now_iso=A)
    after = store.merge_record(saved, record(0.3, B), now_iso=B)
    assert after["resultRevisions"] == saved["resultRevisions"]
    assert after["actual"]["receivedAt"] == B

def test_restoring_an_older_available_snapshot_cannot_replace_new_result():
    current = store.merge_record(None, record(0.4, B), now_iso=B)
    restored = store.merge_record(current, record(0.3, A), now_iso=B)
    assert restored["actual"]["metrics"]["headlineCpiMoM"] == 0.4
    assert len(restored["resultRevisions"]) == 2

def test_legacy_result_keeps_unknown_receipt_status():
    legacy = record(0.3, A)
    del legacy["actual"]["receivedAt"]
    legacy["actual"]["releasedAt"] = A
    migrated = store.merge_record(None, legacy, now_iso=B)
    revision = migrated["resultRevisions"][0]
    assert revision["receiptStatus"] == "LEGACY_UNVERIFIED"
    assert revision["firstObservedAt"] is None
    assert revision["actual"] == legacy["actual"]

def test_corrupt_revision_is_detected_instead_of_silently_discarded():
    saved = store.merge_record(None, record(0.3, A), now_iso=A)
    saved["resultRevisions"][0]["actual"]["metrics"]["headlineCpiMoM"] = 99
    with pytest.raises(ValueError, match="revision_integrity"):
        store.merge_record(saved, record(0.4, B), now_iso=B)

def test_post_prompt_receives_definition_receipt_and_previous_values():
    actual = {"available": True, "metrics": {"headlineCpiYoY": 3.4},
              "metricDefinitions": {"headlineCpiYoY": {"seasonalAdjustment": "NSA"}},
              "previousMetrics": {"headlineCpiYoY": 3.3}, "receivedAt": A, "releasedAt": None}
    prompt = analysis.build_post_prompt({}, {}, actual)
    assert '"seasonalAdjustment": "NSA"' in prompt and A in prompt
    assert '"previousMetrics"' in prompt
    assert "単一の原因を断定しない" in prompt

def test_collector_revision_preserves_previous_runtime_record(monkeypatch, tmp_path):
    import scanner
    old = record(0.3, A)
    old = store.merge_record(None, old, now_iso=A)
    old["lastResultAttemptAt"] = A
    monkeypatch.setattr(scanner, "_MACRO_ANALYSIS", {old["eventId"]: deepcopy(old)})
    monkeypatch.setattr(scanner, "_macro_analysis_restore_once", lambda: None)
    monkeypatch.setattr(scanner, "_MACRO_ANALYSIS_FILE", str(tmp_path / "macro.json"))
    monkeypatch.setattr(scanner, "_ai_now_iso", lambda: B)
    monkeypatch.setattr(scanner, "_macro_important_events", lambda limit: [old])
    calls = []
    def fetch(event):
        calls.append(event["eventId"])
        return record(0.4, B)["actual"]
    monkeypatch.setattr(scanner, "_macro_result_fetch", fetch)
    assert scanner._refresh_macro_results()["resultsFetched"] == 1
    saved = scanner._MACRO_ANALYSIS[old["eventId"]]
    assert len(saved["resultRevisions"]) == 2
    assert old["resultRevisions"][0] in saved["resultRevisions"]
    disk = json.loads((tmp_path / "macro.json").read_text())
    assert disk["items"][old["eventId"]] == saved
    assert (tmp_path / "macro.json").stat().st_mode & 0o777 == 0o600
    scanner._refresh_macro_results()
    assert len(calls) == 1


def test_concurrent_result_updates_keep_every_observed_revision(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import scanner
    monkeypatch.setattr(scanner, "_MACRO_ANALYSIS", {})
    records = [record(i / 100, f"2026-09-11T13:{i:02d}:00Z") for i in range(20)]
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda rec: scanner._macro_merge_record(rec["eventId"], rec, rec["updatedAt"]), records))
    result = scanner._MACRO_ANALYSIS[records[0]["eventId"]]
    assert len(result["resultRevisions"]) == 20
    assert result["actual"]["metrics"]["headlineCpiMoM"] == .19


def test_failed_local_write_preserves_previous_file_and_reports_failure(monkeypatch, tmp_path):
    import scanner
    path = tmp_path / "macro.json"
    path.write_text('{"preserved":true}')
    monkeypatch.setattr(scanner, "_MACRO_ANALYSIS_FILE", str(path))
    monkeypatch.setattr(scanner, "_MACRO_ANALYSIS_STATE", {})
    def fail(*a, **k):
        raise OSError("test_disk_failure")
    monkeypatch.setattr(scanner.argus_persistent_storage, "atomic_write_json", fail)
    assert scanner._macro_analysis_persist() is None
    assert path.read_text() == '{"preserved":true}'
    assert scanner._MACRO_ANALYSIS_STATE["localPersistence"]["status"] == "failed"


def _reaction_record(windows, updated):
    from datetime import datetime, timedelta
    import argus_macro_release_reaction as reaction
    row = record(.3, A)
    row['updatedAt'] = updated
    at = datetime.fromisoformat(row['eventTimeUtc'].replace('Z', '+00:00'))
    def capture(minutes):
        stamp = (at + timedelta(minutes=minutes)).isoformat().replace('+00:00', 'Z')
        return {'capturedAt': stamp, 'source': reaction.PROVIDER,
                'values': {'ES=F': {'price': 100 + minutes / 1000,
                                    'tradedAt': stamp, 'receivedAt': stamp}}}
    row['releaseReaction'] = reaction.build(row['eventId'], row['eventTimeUtc'],
        capture(-5), {name: capture(minutes) for name, minutes in windows.items()})
    return row


def test_newer_explanation_cannot_erase_already_received_reaction_windows():
    import argus_macro_release_reaction as reaction
    earlier = _reaction_record({'+5m': 5, '+60m': 60, '+8h': 480}, '2026-09-11T20:35:00Z')
    later = _reaction_record({'+5m': 5, '+60m': 60}, '2026-09-12T01:00:00Z')
    later['post'] = {'generatedAt': later['updatedAt'], 'reactionWindow': '+60m',
                     'actualRevisionId': store.actual_revision_id(later['actual'])}
    originals = deepcopy((earlier, later))
    merged = store.merge_record(earlier, later, now_iso=later['updatedAt'])
    assert merged['releaseReaction']['latestWindow'] == '+8h'
    assert merged['releaseReaction']['windows']['+8h'] == earlier['releaseReaction']['windows']['+8h']
    assert reaction.revalidate(merged['releaseReaction']) == merged['releaseReaction']
    # The existing 60-minute explanation must not be relabelled as an 8-hour analysis.
    assert merged['post']['reactionWindow'] == '+60m'
    assert (earlier, later) == originals
    restored = store.restore_from_snapshot(store.serialize_snapshot([merged], as_of=B))
    assert restored[merged['eventId']]['releaseReaction'] == merged['releaseReaction']


def test_same_baseline_unions_windows_but_invalid_replacement_does_not_win():
    earlier = _reaction_record({'+5m': 5, '+8h': 480}, '2026-09-11T20:35:00Z')
    later = _reaction_record({'+30m': 30, '+8h': 480}, '2026-09-12T01:00:00Z')
    later['releaseReaction']['windows']['+8h']['values']['ES=F']['tradedAt'] = '2026-09-12T01:00:00Z'
    merged = store.merge_record(earlier, later, now_iso=later['updatedAt'])
    assert set(merged['releaseReaction']['windows']) == {'+5m', '+30m', '+8h'}
    assert merged['releaseReaction']['windows']['+8h']['comparisonValues'] == earlier['releaseReaction']['windows']['+8h']['comparisonValues']
    assert merged['releaseReaction']['actionAuthority'] is False


def test_different_baselines_are_not_spliced_and_other_event_is_not_used():
    earlier = _reaction_record({'+8h': 480}, '2026-09-11T20:35:00Z')
    later = _reaction_record({'+60m': 60}, '2026-09-12T01:00:00Z')
    later['releaseReaction']['baseline']['values']['ES=F']['price'] = 200
    merged = store.merge_record(earlier, later, now_iso=later['updatedAt'])
    assert merged['releaseReaction']['baseline'] == earlier['releaseReaction']['baseline']
    assert set(merged['releaseReaction']['windows']) == {'+8h'}
    earlier['releaseReaction']['eventId'] = 'other-event'
    merged = store.merge_record(earlier, later, now_iso=later['updatedAt'])
    assert merged['releaseReaction']['eventId'] == later['eventId']


def test_macro_default_uses_existing_persistent_root_and_keeps_legacy_file(monkeypatch, tmp_path):
    import scanner
    legacy = tmp_path / 'legacy.json'
    saved = _reaction_record({'+8h': 480}, '2026-09-11T20:35:00Z')
    legacy.write_text(json.dumps({'items': {saved['eventId']: saved}, 'state': {}}))
    original = legacy.read_bytes()
    (tmp_path / 'durable').mkdir()
    monkeypatch.setattr(scanner, '_MACRO_ANALYSIS_FILE', None)
    monkeypatch.setattr(scanner, '_MACRO_ANALYSIS_LEGACY_FILE', str(legacy))
    monkeypatch.setattr(scanner, '_DURABILITY_PATHS', {'root': str(tmp_path / 'durable')})
    monkeypatch.setattr(scanner, '_cost_policy_durable_enabled', lambda: True)
    monkeypatch.setattr(scanner, '_MACRO_ANALYSIS', {})
    monkeypatch.setattr(scanner, '_MACRO_ANALYSIS_STATE', {'restored': False})
    class Reply:
        status_code = 200
        text = json.dumps(store.serialize_snapshot([
            _reaction_record({'+60m': 60}, '2026-09-12T01:00:00Z')], as_of=B))
    monkeypatch.setattr(scanner, '_ledger_get', lambda *a, **kw: Reply())
    scanner._macro_analysis_restore_once()
    path = tmp_path / 'durable/argus_macro_analysis.json'
    assert path.exists() and path.stat().st_mode & 0o777 == 0o600
    assert json.loads(path.read_text())['items'][saved['eventId']]['releaseReaction']['latestWindow'] == '+8h'
    assert legacy.read_bytes() == original
    # A second boot must read the durable copy after /tmp is no longer available.
    legacy.unlink()
    monkeypatch.setattr(scanner, '_MACRO_ANALYSIS', {})
    monkeypatch.setattr(scanner, '_MACRO_ANALYSIS_STATE', {'restored': False})
    scanner._macro_analysis_restore_once()
    assert scanner._MACRO_ANALYSIS[saved['eventId']]['releaseReaction']['latestWindow'] == '+8h'


def test_failed_migration_write_retains_legacy_and_does_not_claim_durability(monkeypatch, tmp_path):
    import scanner
    legacy = tmp_path / 'legacy.json'
    saved = _reaction_record({'+8h': 480}, '2026-09-11T20:35:00Z')
    legacy.write_text(json.dumps({'items': {saved['eventId']: saved}, 'state': {}}))
    original = legacy.read_bytes()
    monkeypatch.setattr(scanner, '_MACRO_ANALYSIS_FILE', None)
    monkeypatch.setattr(scanner, '_MACRO_ANALYSIS_LEGACY_FILE', str(legacy))
    monkeypatch.setattr(scanner, '_DURABILITY_PATHS', {'root': str(tmp_path / 'absent-root')})
    monkeypatch.setattr(scanner, '_cost_policy_durable_enabled', lambda: True)
    monkeypatch.setattr(scanner, '_MACRO_ANALYSIS', {})
    monkeypatch.setattr(scanner, '_MACRO_ANALYSIS_STATE', {'restored': False})
    def unavailable(*a, **kw):
        raise OSError('synthetic_unavailable')
    monkeypatch.setattr(scanner, '_ledger_get', unavailable)
    monkeypatch.setattr(scanner.argus_persistent_storage, 'atomic_write_json', unavailable)
    scanner._macro_analysis_restore_once()
    assert legacy.read_bytes() == original
    assert scanner._MACRO_ANALYSIS[saved['eventId']]['releaseReaction']['latestWindow'] == '+8h'
    assert scanner._MACRO_ANALYSIS_STATE['localPersistence']['status'] == 'failed'


def test_fomc_hold_read_before_the_new_range_is_rechecked_into_the_hike(monkeypatch, tmp_path):
    # 2026-12-10: the 12/9 hike was stored as a hold read two minutes after the
    # statement. Such a result (no decisionDate) is read again; a recheck that
    # finds nothing new keeps it, and the corrected result is a new revision.
    import scanner
    import argus_macro_results as results
    t0, t1, t2 = "2026-12-09T19:02:13Z", "2026-12-10T01:30:00Z", "2026-12-10T08:00:00Z"
    event = {"eventId": "us-fomc-2026-12-09", "eventCode": "FOMC", "phase": "post_result",
             "eventDate": "2026-12-09", "eventTimeUtc": "2026-12-09T19:00:00Z"}
    def fred(rows):
        return {"observations": [{"date": d, "value": str(v)} for d, v in rows]}
    stale_up = fred([("2026-12-09", 4.00), ("2026-12-08", 4.00)])
    stale_lo = fred([("2026-12-09", 3.75), ("2026-12-08", 3.75)])
    legacy = results.parse_fomc(stale_up, stale_lo, {"eventCode": "FOMC"}, t0)
    assert legacy["metrics"]["decision"] == "hold"            # the old reading
    old = store.merge_record(None, {**event, "updatedAt": t0, "actual": legacy}, now_iso=t0)
    old["lastResultAttemptAt"] = t0
    now = {"value": t1}
    monkeypatch.setattr(scanner, "_MACRO_ANALYSIS", {old["eventId"]: deepcopy(old)})
    monkeypatch.setattr(scanner, "_macro_analysis_restore_once", lambda: None)
    monkeypatch.setattr(scanner, "_MACRO_ANALYSIS_FILE", str(tmp_path / "macro.json"))
    monkeypatch.setattr(scanner, "_ai_now_iso", lambda: now["value"])
    monkeypatch.setattr(scanner, "_macro_important_events", lambda limit: [event])
    published = {"up": stale_up, "lo": stale_lo}
    monkeypatch.setattr(scanner, "_fred_raw", lambda sid, **window: deepcopy(
        published["up"] if sid == "DFEDTARU" else published["lo"]))
    # Not yet published: checked, nothing replaced.
    assert scanner._refresh_macro_results()["resultsFetched"] == 0
    assert scanner._MACRO_ANALYSIS[old["eventId"]]["lastResultAttemptAt"] == t1   # it was read again
    kept = scanner._MACRO_ANALYSIS[old["eventId"]]["actual"]
    assert kept["available"] and kept["metrics"]["decision"] == "hold" and kept["status"] == "live"
    # Published (6 hours later): the hike replaces it and the hold stays in the history.
    published.update(up=fred([("2026-12-10", 4.25), ("2026-12-09", 4.00)]),
                     lo=fred([("2026-12-10", 4.00), ("2026-12-09", 3.75)]))
    now["value"] = t2
    assert scanner._refresh_macro_results()["resultsFetched"] == 1
    saved = scanner._MACRO_ANALYSIS[old["eventId"]]
    assert saved["actual"]["metrics"]["decision"] == "hike"
    assert "利上げ（目標レンジ 4.00〜4.25%）" in saved["actual"]["headline"]
    assert len(saved["resultRevisions"]) == 2
    # The corrected result is not read again.
    now["value"] = "2026-12-10T20:00:00Z"
    published["up"] = None
    scanner._refresh_macro_results()
    assert scanner._MACRO_ANALYSIS[old["eventId"]]["actual"]["metrics"]["decision"] == "hike"


def test_an_older_fomc_hold_without_its_decision_day_is_read_again_from_its_own_days(monkeypatch, tmp_path):
    # 2026-12-12: the 9/16 hike (3.50-3.75 -> 3.75-4.00) was stored as a hold and,
    # past the event window, was never read again. It is read from the days
    # around 9/16 and becomes a hike; a correct hold gains its decision day; a
    # result that already has one is left alone.
    import scanner
    import argus_macro_results as results
    t0, t1 = "2026-09-16T18:02:00Z", "2026-12-12T12:00:00Z"
    def fred(rows):
        return {"observations": [{"date": d, "value": str(v)} for d, v in rows]}
    def record(day, hour, up, lo, now):
        event = {"eventId": f"us-fomc-{day}", "eventCode": "FOMC", "phase": "post_result",
                 "eventDate": day, "eventTimeUtc": f"{day}T{hour}:00:00Z"}
        actual = results.parse_fomc(fred(up), fred(lo), {"eventCode": "FOMC"}, now)
        rec = store.merge_record(None, {**event, "updatedAt": now, "actual": actual}, now_iso=now)
        rec["lastResultAttemptAt"] = now
        return rec
    sept = record("2026-09-16", "18", [("2026-09-16", 3.75), ("2026-09-15", 3.75)],
                  [("2026-09-16", 3.50), ("2026-09-15", 3.50)], t0)
    octo = record("2026-10-28", "18", [("2026-10-28", 4.00), ("2026-10-27", 4.00)],
                  [("2026-10-28", 3.75), ("2026-10-27", 3.75)], "2026-10-28T18:02:00Z")
    assert sept["actual"]["metrics"]["decision"] == "hold"
    dec = store.merge_record(None, {"eventId": "us-fomc-2026-12-09", "eventCode": "FOMC",
        "eventDate": "2026-12-09", "eventTimeUtc": "2026-12-09T19:00:00Z", "updatedAt": t0,
        "actual": {"available": True, "status": "live", "headline": "利上げ",
                   "metrics": {"decision": "hike", "decisionDate": "2026-12-09"}}}, now_iso=t0)
    upper = {"2026-09-06": 3.75, "2026-09-16": 3.75, "2026-09-17": 4.00, "2026-09-26": 4.00,
             "2026-10-18": 4.00, "2026-10-28": 4.00, "2026-10-29": 4.00, "2026-11-07": 4.00}
    asked = []
    def fake(sid, limit=16, start=None, end=None):
        asked.append((sid, start, end))
        rows = sorted(((d, v if sid == "DFEDTARU" else v - 0.25) for d, v in upper.items()
                       if start <= d <= end), reverse=True)
        return fred(rows)
    monkeypatch.setattr(scanner, "_MACRO_ANALYSIS", {r["eventId"]: deepcopy(r) for r in (sept, octo, dec)})
    monkeypatch.setattr(scanner, "_macro_analysis_restore_once", lambda: None)
    monkeypatch.setattr(scanner, "_MACRO_ANALYSIS_FILE", str(tmp_path / "macro.json"))
    monkeypatch.setattr(scanner, "_ai_now_iso", lambda: t1)
    monkeypatch.setattr(scanner, "_macro_important_events", lambda limit: [])
    monkeypatch.setattr(scanner, "_fred_raw", fake)
    assert scanner._refresh_macro_results()["resultsFetched"] == 2
    assert ("DFEDTARU", "2026-09-06", "2026-09-26") in asked
    assert not any(start and start.startswith("2026-11-29") for _, start, _ in asked)   # 12/9 not read
    saved = scanner._MACRO_ANALYSIS["us-fomc-2026-09-16"]
    assert saved["actual"]["metrics"]["decision"] == "hike"
    assert saved["actual"]["metrics"]["decisionDate"] == "2026-09-16"
    assert "利上げ（目標レンジ 3.75〜4.00%）" in saved["actual"]["headline"]
    assert len(saved["resultRevisions"]) == 2
    held = scanner._MACRO_ANALYSIS["us-fomc-2026-10-28"]["actual"]["metrics"]
    assert held["decision"] == "hold" and held["decisionDate"] == "2026-10-28"
    # Corrected results are not read again.
    asked.clear()
    scanner._refresh_macro_results()
    assert asked == []
