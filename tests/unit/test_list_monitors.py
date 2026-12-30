# Criterion (AC#3): GET /api/monitors returns list sorted by name, ignoring case.
# Verifies Store.list_monitors sorts monitors by name case-insensitively.
import pytest

from pulseboard.db import Store


@pytest.fixture
def store(tmp_path):
    return Store(str(tmp_path / "test.db"))


def _names(monitors):
    out = []
    for m in monitors:
        out.append(m["name"] if isinstance(m, dict) else m.name)
    return out


def test_list_monitors_mixed_case_names_sorted_ignoring_case(store):
    for name in ["banana", "Apple", "cherry", "Date"]:
        store.create_monitor(name=name, url="http://example.com")

    result = store.list_monitors()

    assert _names(result) == ["Apple", "banana", "cherry", "Date"]


def test_list_monitors_lowercase_before_uppercase_still_alphabetical(store):
    for name in ["zeta", "Alpha", "beta", "Gamma"]:
        store.create_monitor(name=name, url="http://example.com")

    result = store.list_monitors()

    assert _names(result) == ["Alpha", "beta", "Gamma", "zeta"]
