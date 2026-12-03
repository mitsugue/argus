"""2026-11-21: a bridge heartbeat without US prices is told once a day.
2026-12-02: also when the heartbeat stopped together with the prices."""
import argus_web_push as push
import scanner

NOW = 1_795_300_000.0  # a fixed instant


def _state(monkeypatch, *, hb_age=30, opened_ago=3600, price_ages=(), market_open=True, started_ago=7200):
    monkeypatch.setattr(scanner, "_BRIDGE_HB", {"data": {"bridgeMode": "us_only"}, "receivedAt": NOW - hb_age})
    monkeypatch.setattr(scanner, "_US_PRICE_STALL_WATCH_SINCE", NOW - started_ago)
    monkeypatch.setattr(scanner, "_PUSHED_QUOTES",
                        {"US": {f"S{i}": {"ts": NOW - age} for i, age in enumerate(price_ages)}})
    monkeypatch.setattr(scanner, "_us_market_open", lambda: market_open)
    monkeypatch.setattr(scanner, "_us_regular_open_epoch", lambda now: NOW - opened_ago)


def test_heartbeat_without_prices_is_a_note(monkeypatch):
    _state(monkeypatch)
    note = scanner._us_price_stall_note(NOW)
    assert note == {"at": NOW, "lastPriceAgeSeconds": None, "heartbeat": True, "lastHeartbeatAt": NOW - 30}
    _state(monkeypatch, price_ages=(4000, 2500))
    assert scanner._us_price_stall_note(NOW)["lastPriceAgeSeconds"] == 2500


def test_silent_heartbeat_is_a_note_too(monkeypatch):
    # 12/1: the heartbeat stopped together with the prices; that night stayed silent.
    _state(monkeypatch, hb_age=600, price_ages=(5000,))
    note = scanner._us_price_stall_note(NOW)
    assert note["heartbeat"] is False and note["lastHeartbeatAt"] == NOW - 600
    assert note["lastPriceAgeSeconds"] == 5000
    monkeypatch.setattr(scanner, "_BRIDGE_HB", {"data": None, "receivedAt": 0.0})
    note = scanner._us_price_stall_note(NOW)                       # no heartbeat ever
    assert note["heartbeat"] is False and note["lastHeartbeatAt"] is None
    _state(monkeypatch, hb_age=180)
    assert scanner._us_price_stall_note(NOW)["heartbeat"] is True  # the 3-minute edge


def test_no_note_when_prices_flow_or_market_is_quiet_or_just_started(monkeypatch):
    for hb_age in (30, 600):
        _state(monkeypatch, hb_age=hb_age, price_ages=(60,))
        assert scanner._us_price_stall_note(NOW) is None        # prices arrive
        _state(monkeypatch, hb_age=hb_age, price_ages=(1800,))
        assert scanner._us_price_stall_note(NOW) is None        # exactly 30 minutes is not yet a stall
        _state(monkeypatch, hb_age=hb_age, market_open=False)
        assert scanner._us_price_stall_note(NOW) is None        # outside the regular session
        _state(monkeypatch, hb_age=hb_age, opened_ago=600)
        assert scanner._us_price_stall_note(NOW) is None        # first 30 minutes after the open
        _state(monkeypatch, hb_age=hb_age, started_ago=600)
        assert scanner._us_price_stall_note(NOW) is None        # first 30 minutes after a restart
    _state(monkeypatch, started_ago=1800)
    assert scanner._us_price_stall_note(NOW) is not None        # 30 minutes after a restart


def test_one_notice_a_day_for_every_device():
    first = push.us_price_stall_proposals({"at": NOW}, NOW)
    later = push.us_price_stall_proposals({"at": NOW + 600}, NOW + 600)
    assert len(first) == 1 and first[0]["kind"] == "security"
    assert first[0]["key"] == later[0]["key"] and first[0]["key"].startswith("bridge-us-prices:")
    assert first[0]["title"] == "ARGUS 警報｜米国株の値段が届いていません"
    assert "30分以上" in first[0]["body"] and first[0]["hash"] == "#settings"
    assert first[0]["expires"] - first[0]["due"] == push.SECURITY_INTERVAL_SECONDS
    assert push.us_price_stall_proposals(None, NOW) == []
    assert push.us_price_stall_proposals({"at": NOW - 7200}, NOW) == []   # stale note
    assert push.us_price_stall_proposals({"at": True}, NOW) == []
    # the old note (no heartbeat field) keeps the old wording
    assert "橋の心拍は届いていますが" in first[0]["body"]


def test_silent_heartbeat_notice_says_so():
    beat = NOW - 3 * 3600
    alive = push.us_price_stall_proposals({"at": NOW, "heartbeat": True}, NOW)[0]
    quiet = push.us_price_stall_proposals({"at": NOW, "heartbeat": False, "lastHeartbeatAt": beat}, NOW)[0]
    never = push.us_price_stall_proposals({"at": NOW, "heartbeat": False, "lastHeartbeatAt": None}, NOW)[0]
    assert "橋の心拍は届いていますが" in alive["body"]
    assert quiet["key"] == alive["key"] and quiet["title"] == alive["title"] and quiet["kind"] == "security"
    local = push.datetime.fromtimestamp(beat, push._JST)
    assert f"橋の心拍も {local.month}/{local.day} {local:%H:%M} から届いていません。" in quiet["body"]
    assert "30分以上" in quiet["body"] and "Mac mini の OpenD" in quiet["body"]
    assert "橋の心拍も届いていません。" in never["body"]
    assert "橋の心拍は届いていますが" not in quiet["body"] + never["body"]


def test_regular_open_epoch_reads_the_exchange_calendar():
    # 2026-11-20 (Fri) 15:00 UTC: the regular session opened at 14:30 UTC.
    import datetime as dt
    now = dt.datetime(2026, 11, 20, 15, 0, tzinfo=dt.timezone.utc).timestamp()
    opened = scanner._us_regular_open_epoch(now)
    assert opened == dt.datetime(2026, 11, 20, 14, 30, tzinfo=dt.timezone.utc).timestamp()
