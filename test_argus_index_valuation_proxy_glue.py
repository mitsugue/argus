"""The proxy lane reads the owner's weight file, calls J-Quants by date, and keeps
a bounded history, with no network when it is not configured.

The network is faked at requests.get; the weight table is a five-member
fixture with known factors, so the reconstructed PER can be checked exactly.
"""
import json
import os

import pytest

import argus_index_valuation_proxy as proxy_module
import scanner

CODES = ("1001", "1002", "1003", "1004", "1005")
FACTORS = {"1001": 1.0, "1002": 1.0, "1003": 1.0, "1004": 0.1, "1005": 0.5}
CLOSES = {"2026-08-31": {"1001": 1000.0, "1002": 2500.0, "1003": 800.0, "1004": 60000.0, "1005": 9000.0},
          "2026-09-01": {"1001": 1010.0, "1002": 2450.0, "1003": 810.0, "1004": 61000.0, "1005": 9100.0},
          "2026-09-02": {"1001": 1020.0, "1002": 2400.0, "1003": 790.0, "1004": 62000.0, "1005": 9200.0}}
FWD = {"1001": 50.0, "1002": 125.0, "1003": 40.0, "1004": 3000.0, "1005": 450.0}
DIVISOR = 25.0


def _index_close(day):
    return sum(CLOSES[day][c] * FACTORS[c] for c in CODES) / DIVISOR


def _weights_csv():
    total = sum(CLOSES["2026-08-31"][c] * FACTORS[c] for c in CODES)
    lines = [",".join(proxy_module.WEIGHT_COLUMNS)]
    for code in CODES:
        weight = CLOSES["2026-08-31"][code] * FACTORS[code] / total * 100
        lines.append(f'"2026/08/31","{code}","社名","業種","セクター","{weight:.4f}%"')
    lines.append('"本資料は日経の著作物であり、無断で複写、複製、転載または流布することができません。"')
    return ("\r\n".join(lines) + "\r\n").encode("cp932")


class _Response:
    def __init__(self, body):
        self.status_code = 200
        self._body = body

    def json(self):
        return self._body


def _fake_get(calls):
    def get(url, headers=None, params=None, timeout=None):
        calls.append(("bars" if url.endswith("/equities/bars/daily") else "valuation", dict(params or {})))
        assert headers == {"x-api-key": "test-key"}
        day = params["date"]
        if url.endswith("/equities/bars/daily"):
            rows = [{"Date": day, "Code": code + "0", "C": close} for code, close in CLOSES[day].items()]
        else:
            rows = [{"Date": day, "Code": code + "0", "FwdEPS": FWD[code], "EPS": FWD[code] * 0.9}
                    for code in CODES]
        return _Response({"data": rows})
    return get


@pytest.fixture()
def lane(tmp_path, monkeypatch):
    weight_path = tmp_path / "weights.csv"
    weight_path.write_bytes(_weights_csv())
    monkeypatch.setenv(scanner._NK225_WEIGHT_CSV_ENV, str(weight_path))
    monkeypatch.setattr(scanner, "_JQUANTS_API_KEY", "test-key")
    monkeypatch.setattr(scanner, "_DURABILITY_PATHS", {"root": str(tmp_path)})
    monkeypatch.setattr(scanner, "_cost_policy_durable_enabled", lambda: True)
    monkeypatch.setattr(proxy_module, "MINIMUM_PRICED_MEMBERS", 3)
    state = {"status": "NOT_RUN", "restoreAttempted": False, "weightsSha256": None, "weightsAsOf": None,
             "factors": None, "history": {}, "recommendedVariant": "FORECAST_SIGNED",
             "lastAttemptAt": None, "lastError": None, "lastErrorReason": None, "requestsLastWarm": 0}
    monkeypatch.setattr(scanner, "_JP_INDEX_PROXY", state)
    # The per-company dividend reads that follow a warm have their own tests
    # (test_argus_ex_dividend_glue); this lane counts only bars and valuation.
    monkeypatch.setattr(scanner, "_jp_dividend_warm", lambda codes: None)
    monkeypatch.setattr(scanner, "_ai_now_iso", lambda: "2026-09-02T09:00:00Z")
    calls = []
    monkeypatch.setattr(scanner.requests, "get", _fake_get(calls))
    rows = [{"instrumentId": "NIKKEI_225_INDEX", "date": day, "close": _index_close(day)}
            for day in ("2026-09-01", "2026-09-02")]
    return {"state": state, "calls": calls, "rows": rows, "path": tmp_path / "jp_market_valuation_proxy.json"}


def test_the_lane_derives_factors_then_reconstructs_each_session(lane):
    scanner._jp_index_proxy_warm(lane["rows"])
    state = lane["state"]
    assert state["status"] == "AVAILABLE", state
    assert state["factors"]["factors"] == FACTORS
    assert sorted(state["history"]) == ["2026-09-01", "2026-09-02"]
    for day in ("2026-09-01", "2026-09-02"):
        price_sum = sum(CLOSES[day][c] * FACTORS[c] for c in CODES)
        eps_sum = sum(FWD[c] * FACTORS[c] for c in CODES)
        row = state["history"][day]
        assert abs(row["variants"]["FORECAST_SIGNED"]["per"] - price_sum / eps_sum) < 1e-9
        assert abs(row["impliedDivisor"] - DIVISOR) < 1e-6
        assert row["coverage"]["priced"] == 5 and "missingPriceCount" in row["coverage"]
        assert "missingPrice" not in row["coverage"]
    # one bars call for the weight date, then bars + valuation per session
    kinds = [kind for kind, _ in lane["calls"]]
    assert kinds.count("bars") == 3 and kinds.count("valuation") == 2
    saved = json.loads(lane["path"].read_text(encoding="utf-8"))
    assert saved["schemaVersion"] == proxy_module.SCHEMA and sorted(saved["history"]) == ["2026-09-01", "2026-09-02"]
    assert lane["path"].stat().st_mode & 0o777 == 0o600


def test_the_scale_row_and_the_public_view_never_carry_the_table(lane):
    scanner._jp_index_proxy_warm(lane["rows"])
    row = scanner._jp_index_proxy_row("2026-09-03T00:00:00Z")
    assert row["basis"] == proxy_module.PROXY_BASIS and row["date"] == "2026-09-02"
    assert abs(row["indexClose"] - _index_close("2026-09-02")) < 1e-9
    public = scanner._jp_index_proxy_public()
    assert public["status"] == "AVAILABLE" and public["weightsAsOf"] == "2026-08-31"
    assert public["factorCoverage"]["reducedFactorCount"] == 2
    assert [h["date"] for h in public["history"]] == ["2026-09-01", "2026-09-02"]
    text = json.dumps(public, ensure_ascii=False)
    for forbidden in ("weightPct", "1004\": 0.1", "weights.csv", "factors\": {"):
        assert forbidden not in text, forbidden


def test_a_second_warm_only_fills_new_sessions_and_a_new_table_resets(lane):
    scanner._jp_index_proxy_warm(lane["rows"])
    before = len(lane["calls"])
    scanner._jp_index_proxy_warm(lane["rows"])
    assert len(lane["calls"]) == before, "nothing new to fetch"
    # A different weight file means new factors and a fresh history.
    path = os.environ[scanner._NK225_WEIGHT_CSV_ENV]
    with open(path, "ab") as handle:
        handle.write(b"\r\n")
    scanner._jp_index_proxy_warm(lane["rows"])
    assert lane["state"]["factors"]["factors"] == FACTORS
    assert len(lane["calls"]) > before


def test_without_the_weight_file_nothing_is_fetched(lane, monkeypatch):
    monkeypatch.delenv(scanner._NK225_WEIGHT_CSV_ENV)
    scanner._jp_index_proxy_warm(lane["rows"])
    assert lane["state"]["status"] == "NOT_CONFIGURED"
    assert lane["calls"] == []
    assert scanner._jp_index_proxy_row("2026-09-03T00:00:00Z") is None


def test_saved_factors_continue_when_the_weight_file_is_gone(lane, monkeypatch):
    # 2026-12-25: the file did not move to the Mac and every session after
    # 2026-11-13 was silently skipped, with the dividend reads behind it.
    dividends = []
    monkeypatch.setattr(scanner, "_jp_dividend_warm", dividends.append)
    scanner._jp_index_proxy_warm(lane["rows"][:1])
    state, digest = lane["state"], lane["state"]["weightsSha256"]
    assert sorted(state["history"]) == ["2026-09-01"]
    monkeypatch.delenv(scanner._NK225_WEIGHT_CSV_ENV)
    state.update(factors=None, history={}, weightsSha256=None, weightsAsOf=None, restoreAttempted=False)
    lane["calls"].clear()
    scanner._jp_index_proxy_warm(lane["rows"])  # a restart: everything comes back from the saved file
    assert state["status"] == "AVAILABLE" and state["weightFileFound"] == "saved_factors"
    assert sorted(state["history"]) == ["2026-09-01", "2026-09-02"]
    assert state["weightsAsOf"] == "2026-08-31" and state["weightsSha256"] == digest
    assert "2026-09-02" in state["memberCloses"]
    assert len(dividends) == 2
    assert {params["date"] for _, params in lane["calls"]} == {"2026-09-02"}


def test_code_keys_fold_the_check_digit_and_keep_alphanumerics():
    assert scanner._nk225_code_key("72030") == "7203"
    assert scanner._nk225_code_key("285A0") == "285A"
    assert scanner._nk225_code_key("7203") == "7203"
    assert scanner._nk225_code_key(" 543a ") == "543A"


def test_the_weight_file_is_found_by_path_by_name_or_by_default(lane, tmp_path, monkeypatch):
    """A dashboard value may be a name rather than a mounted path; the lane
    looks under the secret directory too, and with no variable tries Nikkei's
    own download name there. The status says which form was found."""
    secret_dir = tmp_path / "secrets"; secret_dir.mkdir()
    monkeypatch.setattr(scanner, "_NK225_SECRET_DIR", str(secret_dir))
    weight_path = os.environ[scanner._NK225_WEIGHT_CSV_ENV]
    # bare name → secret dir
    (secret_dir / "weights.csv").write_bytes(open(weight_path, "rb").read())
    monkeypatch.setenv(scanner._NK225_WEIGHT_CSV_ENV, "weights.csv")
    scanner._jp_index_proxy_warm(lane["rows"])
    assert lane["state"]["status"] == "AVAILABLE"
    assert lane["state"]["weightFileFound"] == "configured_name_in_secret_dir"
    # no variable → default name in secret dir
    (secret_dir / scanner._NK225_WEIGHT_DEFAULT_NAME).write_bytes(open(weight_path, "rb").read())
    monkeypatch.delenv(scanner._NK225_WEIGHT_CSV_ENV)
    lane["state"]["history"].clear()
    scanner._jp_index_proxy_warm(lane["rows"])
    assert lane["state"]["weightFileFound"] == "default_name_in_secret_dir"
    # a variable pointing nowhere, with no default, is still unreadable, not silent
    monkeypatch.setenv(scanner._NK225_WEIGHT_CSV_ENV, str(tmp_path / "missing.csv"))
    (secret_dir / scanner._NK225_WEIGHT_DEFAULT_NAME).unlink()
    (secret_dir / "weights.csv").unlink()  # otherwise the content scan adopts it
    scanner._jp_index_proxy_warm(lane["rows"])
    assert lane["state"]["status"] == "NOT_CONFIGURED"
    assert lane["state"]["lastErrorReason"] == "weight_file_unreadable"
    public = scanner._jp_index_proxy_public()
    assert "secrets" not in json.dumps(public) and "missing.csv" not in json.dumps(public)


def test_an_unreadable_table_yields_diagnostics_without_a_name(lane, tmp_path, monkeypatch):
    """When no candidate opens, the state says what kind of value was set and
    what the secret directory holds, in booleans and counts only."""
    secret_dir = tmp_path / "secrets"; secret_dir.mkdir()
    (secret_dir / "other-secret.pem").write_bytes(b"x")
    (secret_dir / "some_table.csv").write_bytes(b"y")
    monkeypatch.setattr(scanner, "_NK225_SECRET_DIR", str(secret_dir))
    monkeypatch.setenv(scanner._NK225_WEIGHT_CSV_ENV, "nikkei_weights.csv")
    monkeypatch.chdir(tmp_path)
    scanner._jp_index_proxy_warm(lane["rows"])
    state = lane["state"]
    assert state["status"] == "NOT_CONFIGURED" and state["lastErrorReason"] == "weight_file_unreadable"
    diag = dict(state["weightFileDiagnostics"])
    assert diag.pop("secretDirContentScan") == [
        {"sizeBucket": "lt1k", "outcome": "weight_table_columns"},
        {"sizeBucket": "lt1k", "outcome": "weight_table_columns"}]
    assert diag == {"configured": True, "configuredIsAbsolute": False, "configuredContainsSeparator": False,
                    "configuredBasenameIsDefault": False, "configuredEndsWithCsv": True,
                    "secretDirExists": True, "secretDirFileCount": 2, "defaultNameInSecretDir": False,
                    "csvFilesInSecretDir": 1, "defaultNameInProjectRoot": False}
    text = json.dumps(scanner._jp_index_proxy_public(), ensure_ascii=False)
    for forbidden in ("other-secret", "some_table", "nikkei_weights", str(secret_dir)):
        assert forbidden not in text, forbidden
    # A table placed at the project root under the configured name is found.
    (tmp_path / "nikkei_weights.csv").write_bytes(_weights_csv())
    scanner._jp_index_proxy_warm(lane["rows"])
    assert state["weightFileFound"] in ("configured_path", "configured_name_in_project_root")
    assert state["weightFileDiagnostics"] is None


def test_a_table_under_another_name_is_found_by_content(lane, tmp_path, monkeypatch):
    """The owner saved the table under a different file name: the secret
    directory scan adopts it by content, and the scan record carries no name."""
    secret_dir = tmp_path / "secrets"; secret_dir.mkdir()
    (secret_dir / "e_api_private_key.pem").write_bytes(b"-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----\n")
    (secret_dir / "weights_2026_08").write_bytes(_weights_csv())
    monkeypatch.setattr(scanner, "_NK225_SECRET_DIR", str(secret_dir))
    monkeypatch.setenv(scanner._NK225_WEIGHT_CSV_ENV, str(secret_dir / "nikkei_stock_average_weight_jp.csv"))
    monkeypatch.chdir(tmp_path)
    scanner._jp_index_proxy_warm(lane["rows"])
    state = lane["state"]
    assert state["weightFileFound"] == "secret_dir_content_scan"
    assert state["status"] == "AVAILABLE", state["lastErrorReason"]
    text = json.dumps(scanner._jp_index_proxy_public(), ensure_ascii=False)
    for forbidden in ("e_api_private_key", "weights_2026_08", "BEGIN PRIVATE", str(secret_dir)):
        assert forbidden not in text, forbidden


def test_the_content_scan_reports_outcomes_without_names(lane, tmp_path, monkeypatch):
    secret_dir = tmp_path / "secrets"; secret_dir.mkdir()
    (secret_dir / "key.pem").write_bytes(b"-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----\n")
    (secret_dir / "blob.bin").write_bytes(bytes(range(256)) * 8)
    monkeypatch.setattr(scanner, "_NK225_SECRET_DIR", str(secret_dir))
    monkeypatch.setenv(scanner._NK225_WEIGHT_CSV_ENV, "/nowhere/nikkei_stock_average_weight_jp.csv")
    monkeypatch.chdir(tmp_path)
    scanner._jp_index_proxy_warm(lane["rows"])
    diag = lane["state"]["weightFileDiagnostics"]
    assert diag["secretDirContentScan"] == [
        {"sizeBucket": "lt10k", "outcome": "not_text"},
        {"sizeBucket": "lt1k", "outcome": "weight_table_columns"}]
    text = json.dumps(scanner._jp_index_proxy_public(), ensure_ascii=False)
    assert "key.pem" not in text and "blob.bin" not in text and "BEGIN PRIVATE" not in text


def test_the_recommended_variant_is_the_measured_one_and_is_not_restored(lane, tmp_path, monkeypatch):
    """The scale row carries the variant the measurement chose, and a saved
    state naming another variant does not override that code decision."""
    import argus_index_valuation_proxy as proxy
    assert proxy.RECOMMENDED_VARIANT == "FORECAST_COVERED_ONLY"
    lane["state"]["recommendedVariant"] = proxy.RECOMMENDED_VARIANT
    scanner._jp_index_proxy_warm(lane["rows"])
    assert lane["state"]["status"] == "AVAILABLE"
    row = scanner._jp_index_proxy_row("2026-09-10T23:59:59Z")
    latest = lane["state"]["history"][max(lane["state"]["history"])]
    assert row["per"] == latest["variants"]["FORECAST_COVERED_ONLY"]["per"]
    assert row["epsVariant"] == "FORECAST_COVERED_ONLY"


def test_the_index_chart_ladder_reads_the_recommended_variant_eps(lane):
    import argus_index_valuation_proxy as proxy
    lane["state"]["recommendedVariant"] = proxy.RECOMMENDED_VARIANT
    scanner._jp_index_proxy_warm(lane["rows"])
    assert lane["state"]["status"] == "AVAILABLE"
    rows = scanner._jp_index_proxy_eps_history()
    assert rows and all(set(r) >= {"date", "availableFrom", "eps", "per", "epsVariant", "basis"} for r in rows)
    assert all(r["basis"] == "ARGUS_PROXY_INDEX_BASED_PER" and r["epsVariant"] == "FORECAST_COVERED_ONLY" for r in rows)
    latest = lane["state"]["history"][max(lane["state"]["history"])]
    assert rows[-1]["eps"] == latest["variants"]["FORECAST_COVERED_ONLY"]["indexEps"]
    text = json.dumps(rows, ensure_ascii=False)
    assert "factor" not in text.lower() and "ウエート" not in text


def test_proxy_cutoff_selects_latest_visible_session_without_using_later_receipts(lane):
    scanner._jp_index_proxy_warm(lane["rows"])
    history = lane["state"]["history"]
    history["2026-09-01"].update(availableFrom="2026-09-01T09:00:00Z", knownAt="2026-09-01T09:00:00Z")
    history["2026-09-02"].update(availableFrom="2026-09-02T09:00:00Z", knownAt="2026-09-03T01:00:00Z")
    original = json.dumps(history, sort_keys=True)
    # A newer session exists, but it was not received at the requested instant.
    assert scanner._jp_index_proxy_row("2026-09-03T09:00:00+09:00")["date"] == "2026-09-01"
    assert scanner._jp_index_proxy_row("2026-09-03T01:00:00Z")["date"] == "2026-09-02"
    assert scanner._jp_index_proxy_row("2026-09-01T08:59:59Z") is None
    assert json.dumps(history, sort_keys=True) == original


def test_proxy_cutoff_does_not_admit_unknown_or_invalid_receipt_time(lane):
    scanner._jp_index_proxy_warm(lane["rows"])
    for row in lane["state"]["history"].values():
        row.update(availableFrom=None, knownAt=None)
    assert scanner._jp_index_proxy_row("2026-09-03T00:00:00Z") is None
    for row in lane["state"]["history"].values():
        row.update(availableFrom="2026-09-02T09:00:00Z", knownAt="invalid")
    assert scanner._jp_index_proxy_row("2026-09-03T00:00:00Z") is None
    assert scanner._jp_index_proxy_row("invalid") is None


@pytest.mark.skipif(not hasattr(scanner, "_jp_index_factors_on"), reason="the server wiring is released right after its modules")
def test_sessions_built_from_the_table_alone_are_rebuilt_with_each_days_factors(lane, monkeypatch):
    """2026-12-28: the announced changes after the table were never applied;
    a stored session of other factors is built again, then left alone."""
    announced = {"rows": []}
    monkeypatch.setattr(scanner, "_nikkei225_factor_changes", lambda: announced)
    scanner._jp_index_proxy_warm(lane["rows"])
    state = lane["state"]
    first, second = (dict(state["history"][day]) for day in ("2026-09-01", "2026-09-02"))
    # A session saved before this rule has no identity at all; the other's factors changed.
    state["history"]["2026-09-01"].pop("factorIdentity")
    announced["rows"] = [{"effective": "2026-09-02", "code": "1001", "from": 1.0, "to": 3.0, "kind": "SPLIT"}]
    lane["calls"].clear()
    scanner._jp_index_proxy_warm(lane["rows"])
    assert {params["date"] for kind, params in lane["calls"] if kind == "bars"} == {"2026-09-01", "2026-09-02"}
    assert state["history"]["2026-09-01"]["variants"] == first["variants"]
    rebuilt = state["history"]["2026-09-02"]
    assert rebuilt["factorsAsOf"] == "2026-09-02" and rebuilt["factorIdentity"] != second["factorIdentity"]
    used = {**FACTORS, "1001": 3.0}
    expected = sum(CLOSES["2026-09-02"][c] * used[c] for c in CODES) / sum(FWD[c] * used[c] for c in CODES)
    assert abs(rebuilt["variants"]["FORECAST_COVERED_ONLY"]["per"] - expected) < 1e-9
    assert state["factors"]["factors"] == FACTORS          # the table's own factors are never rewritten
    lane["calls"].clear()
    scanner._jp_index_proxy_warm(lane["rows"])
    assert lane["calls"] == []


@pytest.mark.skipif(not hasattr(scanner, "_jp_index_factors_on"), reason="the server wiring is released right after its modules")
def test_a_failed_rebuild_keeps_the_old_session(lane, monkeypatch):
    scanner._jp_index_proxy_warm(lane["rows"])
    state = lane["state"]
    state["history"]["2026-09-02"].pop("factorIdentity")
    old = dict(state["history"]["2026-09-02"])
    monkeypatch.setattr(scanner, "_jq_valuation_for_date", lambda *a, **k: {})
    scanner._jp_index_proxy_warm(lane["rows"])
    assert state["history"]["2026-09-02"] == old


_WATCH_WIRED = pytest.mark.skipif(not hasattr(scanner, "_jp_index_factor_watch_run"),
                                  reason="the server wiring is released right after its modules")


def _split_on_the_second(monkeypatch, announced):
    """1005 is split 1:2 on 9/2: half the price, twice the factor, the same index."""
    monkeypatch.setattr(scanner, "_nikkei225_factor_changes", lambda: announced)
    monkeypatch.setattr(scanner, "_nikkei225_constituent_changes", lambda: {"rows": []})
    whole = scanner._jq_all_for_date

    def bars(day, headers, *args, **kwargs):
        rows = whole(day, headers, *args, **kwargs)
        if day == "2026-09-02":
            rows["10050"].update(C=rows["10050"]["C"] / 2, AdjFactor=0.5)
        return rows
    monkeypatch.setattr(scanner, "_jq_all_for_date", bars)


@_WATCH_WIRED
def test_a_split_that_was_not_entered_is_noted_saved_and_cleared_once_entered(lane, monkeypatch, tmp_path):
    announced = {"rows": []}
    _split_on_the_second(monkeypatch, announced)
    scanner._jp_index_proxy_warm(lane["rows"])
    state = lane["state"]
    note = state["factorWatch"]
    assert note["since"] == "2026-09-02" and note["changes"][0]["splitCodes"] == ["1005"]
    saved = json.load(open(scanner._jp_index_proxy_path(), encoding="utf-8"))
    assert saved["factorWatch"]["missing"] == note and saved["memberSplits"] == {"2026-09-02": {"1005": 0.5}}
    announced["rows"] = [{"effective": "2026-09-02", "code": "1005", "from": 0.5, "to": 1.0, "kind": "SPLIT"}]
    scanner._jp_index_proxy_warm(lane["rows"])
    assert state["factorWatch"] is None and state["factorWatchError"] is None and state["status"] == "AVAILABLE"


@_WATCH_WIRED
def test_a_failing_watch_never_stops_the_lane(lane, monkeypatch):
    monkeypatch.setattr(scanner.jp_index_factor_watch, "note", lambda **kwargs: 1 / 0)
    scanner._jp_index_proxy_warm(lane["rows"])
    assert lane["state"]["status"] == "AVAILABLE" and lane["state"]["factorWatchError"] == "ZeroDivisionError"


@_WATCH_WIRED
def test_the_note_reaches_the_notices_with_the_company_name(monkeypatch):
    sent, asked = [], []
    monkeypatch.setattr(scanner, "_JP_INDEX_PROXY", {"factorWatch": {
        "since": "2026-09-02", "changes": [{"splitCodes": ["1005"]}], "membersWithoutFactor": [], "membersWithoutPrice": 0}})
    monkeypatch.setattr(scanner, "_jq_name_for",
                        lambda code, allow_provider_fetch=True: asked.append(allow_provider_fetch) or "試験社")
    monkeypatch.setattr(scanner.argus_web_push, "configuration", lambda env: {"configured": True})
    monkeypatch.setattr(scanner.argus_web_push, "nikkei_factor_proposals",
                        lambda note, now, names: [{"key": "k", "names": names, "since": note["since"]}])
    monkeypatch.setattr(scanner._WEB_PUSH, "tick", sent.extend)
    scanner._web_push_tick()
    assert {"key": "k", "names": {"1005": "試験社"}, "since": "2026-09-02"} in sent and asked == [False]
