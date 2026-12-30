# Criterion (AC#9): pause and resume return the monitor; a paused monitor is
# not checked. Store.set_paused toggles `paused` and returns the monitor,
# or None for an unknown id.
import pytest

from pulseboard.db import Store


@pytest.fixture
def store(tmp_path):
    return Store(str(tmp_path / "pulseboard.db"))


def _create(store):
    return store.create_monitor(
        name="m1", url="http://example.com", interval_seconds=60
    )


def test_set_paused_true_marks_monitor_paused_and_returns_it(store):
    m = _create(store)
    mid = m["id"] if isinstance(m, dict) else m.id
    result = store.set_paused(mid, True)
    assert result is not None
    paused = result["paused"] if isinstance(result, dict) else result.paused
    assert bool(paused) is True


def test_set_paused_false_resumes_monitor_and_returns_it(store):
    m = _create(store)
    mid = m["id"] if isinstance(m, dict) else m.id
    store.set_paused(mid, True)
    result = store.set_paused(mid, False)
    assert result is not None
    paused = result["paused"] if isinstance(result, dict) else result.paused
    assert bool(paused) is False


def test_set_paused_unknown_id_returns_none(store):
    assert store.set_paused(999999, True) is None
