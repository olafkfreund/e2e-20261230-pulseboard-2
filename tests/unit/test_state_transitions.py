# AC#6: ok sets up; two failed in a row set down; single failure no change
import pytest

from pulseboard.db import Store


@pytest.fixture
def store(tmp_path):
    return Store(str(tmp_path / "pulseboard.db"))


def _make_monitor(store):
    return store.create_monitor(name="m", url="http://example.test")


def _state(store, monitor):
    mid = monitor["id"] if isinstance(monitor, dict) else getattr(monitor, "id", monitor)
    m = store.get_monitor(mid)
    return m["state"] if isinstance(m, dict) else m.state


def _record(store, monitor, ok):
    mid = monitor["id"] if isinstance(monitor, dict) else getattr(monitor, "id", monitor)
    _record.counter += 1
    return store.record_check(
        mid,
        at=f"2026-01-01T00:00:{_record.counter:02d}Z",
        ok=ok,
        status_code=200 if ok else None,
        duration_ms=10,
        error=None if ok else "boom",
    )


_record.counter = 0


def test_record_check_ok_sets_state_up(store):
    monitor = _make_monitor(store)
    _record(store, monitor, True)
    assert _state(store, monitor) == "up"


def test_record_check_two_failures_in_a_row_sets_state_down(store):
    monitor = _make_monitor(store)
    _record(store, monitor, True)
    _record(store, monitor, False)
    _record(store, monitor, False)
    assert _state(store, monitor) == "down"


def test_record_check_single_failure_leaves_state_unchanged(store):
    monitor = _make_monitor(store)
    _record(store, monitor, True)
    _record(store, monitor, False)
    assert _state(store, monitor) == "up"
