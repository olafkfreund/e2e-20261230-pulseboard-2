# Criterion (AC#7): one incident opens with started_at of the first failed check;
# the next ok check ends it. There is never more than one open incident.
# A monitor becomes down after two consecutive failed checks; the incident
# then opens with started_at of the first of those two failed checks.

import pytest

from pulseboard.db import Store


@pytest.fixture
def store(tmp_path):
    s = Store(str(tmp_path / "pulseboard.db"))
    yield s
    s.close()


@pytest.fixture
def monitor_id(store):
    return store.create_monitor(name="m1", url="http://example.test")["id"]


def _incidents(store, monitor_id):
    return [i for i in store.list_incidents() if i["monitor_id"] == monitor_id]


def _check(store, monitor_id, ok, at):
    store.record_check(
        monitor_id,
        at=at,
        ok=ok,
        status_code=200 if ok else None,
        duration_ms=1,
        error=None if ok else "boom",
    )


def test_record_check_first_failure_opens_incident_with_started_at_of_failed_check(store, monitor_id):
    _check(store, monitor_id, False, "2024-01-01T00:00:00Z")
    _check(store, monitor_id, False, "2024-01-01T00:00:30Z")
    incidents = _incidents(store, monitor_id)
    assert len(incidents) == 1
    assert incidents[0]["started_at"] == "2024-01-01T00:00:00Z"
    assert incidents[0]["ended_at"] is None


def test_record_check_repeated_failures_keep_single_open_incident(store, monitor_id):
    _check(store, monitor_id, False, "2024-01-01T00:00:00Z")
    _check(store, monitor_id, False, "2024-01-01T00:01:00Z")
    _check(store, monitor_id, False, "2024-01-01T00:02:00Z")
    incidents = _incidents(store, monitor_id)
    open_incidents = [i for i in incidents if i["ended_at"] is None]
    assert len(incidents) == 1
    assert len(open_incidents) == 1
    assert incidents[0]["started_at"] == "2024-01-01T00:00:00Z"


def test_record_check_next_ok_ends_incident(store, monitor_id):
    _check(store, monitor_id, False, "2024-01-01T00:00:00Z")
    _check(store, monitor_id, False, "2024-01-01T00:01:00Z")
    _check(store, monitor_id, True, "2024-01-01T00:02:00Z")
    incidents = _incidents(store, monitor_id)
    assert len(incidents) == 1
    assert incidents[0]["started_at"] == "2024-01-01T00:00:00Z"
    assert incidents[0]["ended_at"] == "2024-01-01T00:02:00Z"


def test_record_check_ok_without_failure_creates_no_incident(store, monitor_id):
    _check(store, monitor_id, True, "2024-01-01T00:00:00Z")
    assert _incidents(store, monitor_id) == []


def test_record_check_failure_after_recovery_opens_new_incident(store, monitor_id):
    _check(store, monitor_id, False, "2024-01-01T00:00:00Z")
    _check(store, monitor_id, False, "2024-01-01T00:00:30Z")
    _check(store, monitor_id, True, "2024-01-01T00:01:00Z")
    _check(store, monitor_id, False, "2024-01-01T00:02:00Z")
    _check(store, monitor_id, False, "2024-01-01T00:02:30Z")
    incidents = _incidents(store, monitor_id)
    open_incidents = [i for i in incidents if i["ended_at"] is None]
    assert len(incidents) == 2
    assert len(open_incidents) == 1
    assert open_incidents[0]["started_at"] == "2024-01-01T00:02:00Z"
