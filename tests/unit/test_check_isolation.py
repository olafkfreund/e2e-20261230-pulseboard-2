# Criterion (AC#5): A slow address does not delay the checks of other monitors.
# Unit-level: recording a check for one monitor does not affect another
# monitor's state.
import pytest

from pulseboard.db import Store

AT = "2026-01-01T00:00:00Z"


@pytest.fixture
def store(tmp_path):
    s = Store(str(tmp_path / "pulseboard.db"))
    yield s
    s.close()


def test_record_check_for_one_monitor_leaves_other_monitor_history_unchanged(store):
    first = store.create_monitor("slow", "http://slow.example.com")
    second = store.create_monitor("fast", "http://fast.example.com")

    store.record_check(first["id"], AT, False, None, 10, "timeout")

    assert store.list_checks(second["id"]) == []


def test_record_check_for_one_monitor_records_only_for_that_monitor(store):
    first = store.create_monitor("slow", "http://slow.example.com")
    second = store.create_monitor("fast", "http://fast.example.com")

    store.record_check(first["id"], AT, True, 200, 10, None)
    store.record_check(second["id"], AT, False, None, 20, "timeout")

    assert len(store.list_checks(first["id"])) == 1
    assert len(store.list_checks(second["id"])) == 1
