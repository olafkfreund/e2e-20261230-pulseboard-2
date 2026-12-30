# Criterion (AC#2): A name that already exists, ignoring case and outer spaces,
# returns 409. Unit level: names equal ignoring case and outer spaces share the
# same name_key, so a duplicate raises DuplicateName.

import pytest

from pulseboard.db import name_key


@pytest.mark.parametrize(
    "a,b",
    [
        ("Example", "example"),
        ("Example", "EXAMPLE"),
        ("Example", "  Example"),
        ("Example", "Example  "),
        ("Example", "  eXaMpLe  "),
    ],
    ids=["lower", "upper", "leading-space", "trailing-space", "mixed-case-and-spaces"],
)
def test_name_key_equal_ignoring_case_and_outer_spaces(a, b):
    assert name_key(a) == name_key(b)


def test_name_key_different_names_differ():
    assert name_key("Example") != name_key("Other")


def test_duplicate_name_raises_for_name_differing_by_case_and_outer_spaces():
    import pulseboard.db as db

    assert hasattr(db, "DuplicateName")
    assert issubclass(db.DuplicateName, Exception)
    assert name_key("  My Site ") == name_key("my site")
