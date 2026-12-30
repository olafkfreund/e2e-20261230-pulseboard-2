import sqlite3

import pytest

from pulseboard.db import DuplicateName, Store

T1 = "2027-03-01T09:00:00Z"
T2 = "2027-03-01T09:01:00Z"
T3 = "2027-03-01T09:02:00Z"
T4 = "2027-03-01T09:03:00Z"

MONITOR_KEYS = {
    "id", "name", "url", "interval_seconds", "timeout_seconds",
    "paused", "state", "last_checked_at",
}
CHECK_KEYS = {"id", "monitor_id", "at", "ok", "status_code", "duration_ms", "error"}
INCIDENT_KEYS = {"id", "monitor_id", "started_at", "ended_at"}


@pytest.fixture
def store(tmp_db):
    s = Store(tmp_db)
    yield s
    s.close()


def fail(store, mid, at):
    return store.record_check(mid, at, False, None, 12, "connection refused")


def ok(store, mid, at):
    return store.record_check(mid, at, True, 200, 7, None)


def test_creates_file_and_schema(tmp_path):
    path = tmp_path / "sub" / "new.db"
    s = Store(path)
    assert path.exists()
    assert s.list_monitors() == []
    s.close()


def test_create_and_get_monitor_shape(store):
    m = store.create_monitor("  Website ", "https://example.com/", 30, 3)
    assert set(m) == MONITOR_KEYS
    assert m == {
        "id": m["id"],
        "name": "Website",
        "url": "https://example.com/",
        "interval_seconds": 30,
        "timeout_seconds": 3,
        "paused": False,
        "state": "unknown",
        "last_checked_at": None,
    }
    assert isinstance(m["id"], int)
    assert store.get_monitor(m["id"]) == m
    assert store.get_monitor(9999) is None


def test_defaults(store):
    m = store.create_monitor("a", "http://a")
    assert m["interval_seconds"] == 60
    assert m["timeout_seconds"] == 5


def test_duplicate_name_ignores_case_and_spaces(store):
    store.create_monitor("Website", "https://example.com")
    with pytest.raises(DuplicateName):
        store.create_monitor("  wEbSiTe  ", "https://other.example.com")
    assert len(store.list_monitors()) == 1


def test_list_sorted_by_name_ignoring_case(store):
    for name in ["beta", "Alpha", "charlie", "Bravo", "alpha2"]:
        store.create_monitor(name, "http://x")
    assert [m["name"] for m in store.list_monitors()] == [
        "Alpha", "alpha2", "beta", "Bravo", "charlie",
    ]


def test_pause_resume(store):
    m = store.create_monitor("a", "http://a")
    paused = store.set_paused(m["id"], True)
    assert paused["paused"] is True
    assert store.active_monitors() == []
    resumed = store.set_paused(m["id"], False)
    assert resumed["paused"] is False
    assert [x["id"] for x in store.active_monitors()] == [m["id"]]
    assert store.set_paused(9999, True) is None


def test_delete_cascades(store, tmp_db):
    m = store.create_monitor("a", "http://a")
    other = store.create_monitor("b", "http://b")
    fail(store, m["id"], T1)
    fail(store, m["id"], T2)
    ok(store, other["id"], T1)
    assert store.list_incidents()
    assert store.delete_monitor(m["id"]) is True
    assert store.delete_monitor(m["id"]) is False
    assert store.get_monitor(m["id"]) is None
    assert store.list_checks(m["id"]) == []
    assert store.list_incidents() == []
    assert len(store.list_checks(other["id"])) == 1
    with sqlite3.connect(tmp_db) as raw:
        assert raw.execute(
            "SELECT COUNT(*) FROM checks WHERE monitor_id = ?", (m["id"],)
        ).fetchone()[0] == 0


def test_check_shape_and_order(store):
    m = store.create_monitor("a", "http://a")
    c = ok(store, m["id"], T1)
    assert set(c) == CHECK_KEYS
    assert c["ok"] is True and c["status_code"] == 200 and c["error"] is None
    assert c["duration_ms"] == 7 and c["at"] == T1
    fail(store, m["id"], T2)
    ok(store, m["id"], T3)
    checks = store.list_checks(m["id"])
    assert [x["at"] for x in checks] == [T3, T2, T1]
    assert checks[1]["ok"] is False
    assert checks[1]["status_code"] is None
    assert checks[1]["error"] == "connection refused"
    assert [x["at"] for x in store.list_checks(m["id"], limit=2)] == [T3, T2]


def test_ok_sets_up_and_last_checked(store):
    m = store.create_monitor("a", "http://a")
    ok(store, m["id"], T1)
    got = store.get_monitor(m["id"])
    assert got["state"] == "up"
    assert got["last_checked_at"] == T1


def test_single_failure_keeps_state(store):
    m = store.create_monitor("a", "http://a")
    fail(store, m["id"], T1)
    assert store.get_monitor(m["id"])["state"] == "unknown"
    ok(store, m["id"], T2)
    fail(store, m["id"], T3)
    got = store.get_monitor(m["id"])
    assert got["state"] == "up"
    assert got["last_checked_at"] == T3
    assert store.list_incidents() == []


def test_two_failures_open_one_incident(store):
    m = store.create_monitor("a", "http://a")
    ok(store, m["id"], T1)
    fail(store, m["id"], T2)
    fail(store, m["id"], T3)
    assert store.get_monitor(m["id"])["state"] == "down"
    incidents = store.list_incidents()
    assert len(incidents) == 1
    assert set(incidents[0]) == INCIDENT_KEYS
    assert incidents[0]["monitor_id"] == m["id"]
    assert incidents[0]["started_at"] == T2
    assert incidents[0]["ended_at"] is None

    fail(store, m["id"], T4)
    assert len(store.list_incidents()) == 1
    assert store.get_monitor(m["id"])["state"] == "down"


def test_ok_closes_incident(store):
    m = store.create_monitor("a", "http://a")
    fail(store, m["id"], T1)
    fail(store, m["id"], T2)
    ok(store, m["id"], T3)
    assert store.get_monitor(m["id"])["state"] == "up"
    incidents = store.list_incidents()
    assert incidents == [
        {"id": incidents[0]["id"], "monitor_id": m["id"], "started_at": T1, "ended_at": T3}
    ]
    assert store.list_incidents(open_only=True) == []


def test_incidents_newest_first_and_open_filter(store):
    m = store.create_monitor("a", "http://a")
    fail(store, m["id"], T1)
    fail(store, m["id"], T2)
    ok(store, m["id"], T3)
    fail(store, m["id"], T4)
    fail(store, m["id"], "2027-03-01T09:04:00Z")
    incidents = store.list_incidents()
    assert [i["started_at"] for i in incidents] == [T4, T1]
    open_ones = store.list_incidents(open_only=True)
    assert [i["started_at"] for i in open_ones] == [T4]


def test_result_dropped_for_paused_or_deleted(store):
    m = store.create_monitor("a", "http://a")
    store.set_paused(m["id"], True)
    assert ok(store, m["id"], T1) is None
    assert store.list_checks(m["id"]) == []
    assert store.get_monitor(m["id"])["state"] == "unknown"
    store.delete_monitor(m["id"])
    assert fail(store, m["id"], T2) is None


def test_summary_counts(store):
    assert store.summary() == {"total": 0, "up": 0, "down": 0, "unknown": 0, "paused": 0}
    up = store.create_monitor("up", "http://a")
    down = store.create_monitor("down", "http://b")
    store.create_monitor("unknown", "http://c")
    paused_up = store.create_monitor("paused", "http://d")
    ok(store, up["id"], T1)
    fail(store, down["id"], T1)
    fail(store, down["id"], T2)
    ok(store, paused_up["id"], T1)
    store.set_paused(paused_up["id"], True)
    s = store.summary()
    assert s == {"total": 4, "up": 1, "down": 1, "unknown": 1, "paused": 1}
    assert s["up"] + s["down"] + s["unknown"] + s["paused"] == s["total"]


def test_reopen_keeps_data_and_open_incident(tmp_db):
    s = Store(tmp_db)
    m = s.create_monitor("a", "http://a")
    fail(s, m["id"], T1)
    fail(s, m["id"], T2)
    s.close()

    s2 = Store(tmp_db)
    try:
        assert s2.get_monitor(m["id"])["state"] == "down"
        assert len(s2.list_checks(m["id"])) == 2
        assert len(s2.list_incidents(open_only=True)) == 1
        fail(s2, m["id"], T3)
        incidents = s2.list_incidents()
        assert len(incidents) == 1
        assert incidents[0]["started_at"] == T1
        assert incidents[0]["ended_at"] is None
        ok(s2, m["id"], T4)
        assert s2.list_incidents()[0]["ended_at"] == T4
    finally:
        s2.close()


def test_reopen_after_single_failure_then_failure_opens_incident(tmp_db):
    s = Store(tmp_db)
    m = s.create_monitor("a", "http://a")
    fail(s, m["id"], T1)
    s.close()
    s2 = Store(tmp_db)
    try:
        fail(s2, m["id"], T2)
        assert s2.get_monitor(m["id"])["state"] == "down"
        assert [i["started_at"] for i in s2.list_incidents()] == [T1]
    finally:
        s2.close()


def test_threaded_access(store):
    import threading

    m = store.create_monitor("a", "http://a")

    def worker(n):
        for i in range(20):
            store.record_check(m["id"], f"2027-03-01T10:{n:02d}:{i:02d}Z", False, 500, 1, "HTTP 500")

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(store.list_checks(m["id"], limit=100)) == 80
    assert len(store.list_incidents(open_only=True)) == 1
