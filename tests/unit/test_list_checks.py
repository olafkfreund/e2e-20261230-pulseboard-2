# Criterion (AC#8): list_checks returns checks newest first; the limit keeps
# the newest ones.

import pytest

from pulseboard.db import Store


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "pulseboard.db")
    yield s
    s.close()


@pytest.fixture
def monitor_id(store):
    return store.create_monitor("example", "http://example.invalid")["id"]


def _stamp(i):
    return f"2024-01-01T00:00:{i:02d}Z"


def _seed(store, monitor_id, count):
    for i in range(count):
        store.record_check(monitor_id, _stamp(i), True, 200, i, None)


def _stamps(rows):
    return [r["at"] for r in rows]


def test_list_checks_multiple_checks_returns_newest_first(store, monitor_id):
    _seed(store, monitor_id, 5)
    rows = store.list_checks(monitor_id)
    assert _stamps(rows) == [_stamp(4), _stamp(3), _stamp(2), _stamp(1), _stamp(0)]


def test_list_checks_limit_keeps_newest_ones(store, monitor_id):
    _seed(store, monitor_id, 5)
    rows = store.list_checks(monitor_id, limit=2)
    assert _stamps(rows) == [_stamp(4), _stamp(3)]
