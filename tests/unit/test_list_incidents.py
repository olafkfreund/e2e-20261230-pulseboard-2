# Criterion (AC#7): incidents are listed newest first; open_only=True (open=true)
# returns only open incidents.
import pytest

from pulseboard.db import Store

T1 = "2024-01-01T00:00:00Z"
T2 = "2024-01-01T00:01:00Z"
T3 = "2024-01-01T00:02:00Z"
T4 = "2024-01-01T00:03:00Z"
T5 = "2024-01-01T00:04:00Z"
T6 = "2024-01-01T00:05:00Z"


@pytest.fixture
def store(tmp_path):
    s = Store(str(tmp_path / "pulseboard.db"))
    yield s
    s.close()


def _fail(store, mid, at):
    store.record_check(mid, at, False, None, 10, "boom")


def _seed(store):
    """One closed incident (started T1) then one open incident (started T4)."""
    mid = store.create_monitor(name="m", url="http://example.com")["id"]
    _fail(store, mid, T1)
    _fail(store, mid, T2)
    store.record_check(mid, T3, True, 200, 10, None)
    _fail(store, mid, T4)
    _fail(store, mid, T5)
    return mid


def test_list_incidents_multiple_returns_newest_first(store):
    _seed(store)
    incidents = store.list_incidents()
    assert [i["started_at"] for i in incidents] == [T4, T1]


def test_list_incidents_open_only_returns_only_open(store):
    _seed(store)
    incidents = store.list_incidents(open_only=True)
    assert [i["started_at"] for i in incidents] == [T4]
    assert incidents[0]["ended_at"] is None
