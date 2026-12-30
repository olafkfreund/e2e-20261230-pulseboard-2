# AC#10: paused counts only as paused; last four add up to total
import pytest

from pulseboard.db import Store


@pytest.fixture
def store(tmp_path):
    return Store(str(tmp_path / "test.db"))


def test_summary_empty_store_all_zero(store):
    summary = store.summary()
    assert summary["total"] == 0
    assert summary["paused"] == 0


def test_summary_paused_monitor_counts_only_as_paused(store):
    mid = store.create_monitor(name="m1", url="http://example.com")
    store.set_paused(mid["id"], True)
    summary = store.summary()
    assert summary["total"] == 1
    assert summary["paused"] == 1
    assert summary["up"] == 0
    assert summary["down"] == 0
    assert summary["unknown"] == 0


def test_summary_parts_add_up_to_total(store):
    for i in range(3):
        store.create_monitor(name=f"m{i}", url=f"http://example.com/{i}")
    paused_id = store.create_monitor(name="p", url="http://example.com/p")
    store.set_paused(paused_id["id"], True)
    summary = store.summary()
    assert summary["total"] == 4
    assert (
        summary["up"] + summary["down"] + summary["unknown"] + summary["paused"]
        == summary["total"]
    )
