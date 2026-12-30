# Criterion (AC#3): DELETE removes checks and incidents of the monitor; 404 for unknown id.
# Unit level: Store.delete_monitor cascades to checks and incidents, and
# get_monitor returns None for an unknown id.

import pytest

from pulseboard.db import Store


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "pulseboard.db")
    yield s
    s.close()


def _fail_twice(store, monitor_id):
    store.record_check(monitor_id, "2024-01-01T00:00:00Z", False, 500, 10, "err")
    store.record_check(monitor_id, "2024-01-01T00:01:00Z", False, 500, 10, "err")


def test_get_monitor_unknown_id_returns_none(store):
    assert store.get_monitor(999999) is None


def test_delete_monitor_removes_monitor(store):
    monitor = store.create_monitor("m1", "http://example.com")
    store.delete_monitor(monitor["id"])
    assert store.get_monitor(monitor["id"]) is None


def test_delete_monitor_removes_checks_and_incidents(store):
    monitor = store.create_monitor("m2", "http://example.com")
    monitor_id = monitor["id"]
    _fail_twice(store, monitor_id)
    assert len(store.list_checks(monitor_id)) == 2
    assert len(store.list_incidents()) == 1
    store.delete_monitor(monitor_id)
    assert store.list_checks(monitor_id) == []
    assert [i for i in store.list_incidents() if i["monitor_id"] == monitor_id] == []
