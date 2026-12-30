# Criterion (AC#4): checks every monitor that is not paused.
# Store.active_monitors must return only non-paused monitors for scheduling.
import pytest

from pulseboard.db import Store


@pytest.fixture
def store(tmp_path):
    return Store(str(tmp_path / "pulseboard.db"))


def _names(monitors):
    return {m["name"] for m in monitors}


def test_active_monitors_paused_monitor_excluded(store):
    store.create_monitor(name="running", url="http://example.com/a")
    paused = store.create_monitor(name="paused", url="http://example.com/b")
    store.set_paused(paused["id"], True)

    assert _names(store.active_monitors()) == {"running"}


def test_active_monitors_none_paused_returns_all(store):
    store.create_monitor(name="one", url="http://example.com/1")
    store.create_monitor(name="two", url="http://example.com/2")

    assert _names(store.active_monitors()) == {"one", "two"}


def test_active_monitors_all_paused_returns_empty(store):
    only = store.create_monitor(name="only", url="http://example.com/x")
    store.set_paused(only["id"], True)

    assert list(store.active_monitors()) == []
