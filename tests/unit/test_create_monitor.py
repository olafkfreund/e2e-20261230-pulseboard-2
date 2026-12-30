# Criterion (AC#2): POST /api/monitors returns monitor with paused false,
# state unknown, last_checked_at null.
# Unit-level check of Store.create_monitor applying these defaults.

import pytest

from pulseboard.db import Store


@pytest.fixture
def store(tmp_path):
    return Store(str(tmp_path / "pulseboard.db"))


def _create(store):
    return store.create_monitor(name="example", url="http://example.com")


def test_create_monitor_new_monitor_is_not_paused(store):
    monitor = _create(store)
    assert monitor["paused"] is False


def test_create_monitor_new_monitor_state_is_unknown(store):
    monitor = _create(store)
    assert monitor["state"] == "unknown"


def test_create_monitor_new_monitor_last_checked_at_is_null(store):
    monitor = _create(store)
    assert monitor["last_checked_at"] is None
