# Criterion (AC#14 support): service-wide UTC time format helpers must produce
# the required Z-suffixed format used across the service
# (pulseboard/timeutil.py::to_str).
from datetime import datetime, timedelta, timezone

import pytest

from pulseboard.timeutil import to_str


def test_to_str_utc_datetime_ends_with_z():
    dt = datetime(2024, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    assert to_str(dt).endswith("Z")


def test_to_str_utc_datetime_has_no_offset_suffix():
    dt = datetime(2024, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    assert "+00:00" not in to_str(dt)


def test_to_str_utc_datetime_exact_format():
    dt = datetime(2024, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    assert to_str(dt) == "2024-01-02T03:04:05Z"


def test_to_str_non_utc_datetime_converted_to_utc():
    tz = timezone(timedelta(hours=2))
    dt = datetime(2024, 1, 2, 5, 4, 5, tzinfo=tz)
    assert to_str(dt) == "2024-01-02T03:04:05Z"


@pytest.mark.parametrize(
    "dt,expected",
    [
        (datetime(2023, 12, 31, 23, 59, 59, tzinfo=timezone.utc), "2023-12-31T23:59:59Z"),
        (datetime(2000, 1, 1, 0, 0, 0, tzinfo=timezone.utc), "2000-01-01T00:00:00Z"),
    ],
    ids=["end-of-year", "start-of-millennium"],
)
def test_to_str_various_datetimes_z_suffixed(dt, expected):
    assert to_str(dt) == expected
