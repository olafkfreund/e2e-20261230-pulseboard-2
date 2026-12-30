# Criterion (AC#11): data persists; open incident stays open, no second one opens
# after reopening the same DB file.

import pytest

from pulseboard.db import Store


@pytest.fixture
def db_path(tmp_path):
    return str(tmp_path / "pulseboard.db")


def _fail(store, monitor_id, at):
    return store.record_check(monitor_id, at, False, None, 10, "boom")


def _down_monitor(db_path):
    """Create a monitor with an open incident, then close the store."""
    store = Store(db_path)
    monitor = store.create_monitor("api", "http://example.invalid")
    _fail(store, monitor["id"], "2024-01-01T00:00:00Z")
    _fail(store, monitor["id"], "2024-01-01T00:01:00Z")
    assert len(store.list_incidents(open_only=True)) == 1
    store.close()
    return monitor["id"]


def test_reopen_same_db_file_open_incident_stays_open(db_path):
    monitor_id = _down_monitor(db_path)

    store2 = Store(db_path)
    open_incidents = store2.list_incidents(open_only=True)
    assert len(open_incidents) == 1
    assert open_incidents[0]["monitor_id"] == monitor_id
    assert open_incidents[0]["ended_at"] is None
    store2.close()


def test_reopen_same_db_file_monitor_and_checks_persist(db_path):
    monitor_id = _down_monitor(db_path)

    store2 = Store(db_path)
    monitor = store2.get_monitor(monitor_id)
    assert monitor is not None
    assert monitor["name"] == "api"
    assert monitor["state"] == "down"
    assert len(store2.list_checks(monitor_id)) == 2
    store2.close()


def test_reopen_same_db_file_no_second_incident_opens(db_path):
    monitor_id = _down_monitor(db_path)

    store2 = Store(db_path)
    _fail(store2, monitor_id, "2024-01-01T00:02:00Z")
    assert len(store2.list_incidents()) == 1
    assert len(store2.list_incidents(open_only=True)) == 1
    store2.close()
