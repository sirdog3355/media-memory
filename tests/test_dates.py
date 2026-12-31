from datetime import date

import pytest

from media_memory.dates import ago, describe

TODAY = date(2026, 12, 31)


@pytest.mark.parametrize(
    ("then", "expected"),
    [
        (date(2027, 1, 2), "today"),  # another machine's clock was ahead
        (date(2026, 12, 31), "today"),
        (date(2026, 12, 30), "yesterday"),
        (date(2026, 12, 28), "3 days ago"),
        (date(2026, 12, 1), "30 days ago"),
        (date(2026, 11, 30), "1 month ago"),
        (date(2026, 1, 1), "11 months ago"),
        (date(2025, 12, 31), "1 year ago"),
        (date(2024, 6, 1), "2 years ago"),
    ],
)
def test_ago(then, expected):
    assert ago(then, TODAY) == expected


def test_ago_across_a_short_month():
    assert ago(date(2026, 1, 31), date(2026, 2, 28)) == "28 days ago"


@pytest.mark.parametrize(
    ("then", "expected"),
    [
        (date(2026, 12, 31), "today"),
        (date(2026, 12, 30), "yesterday"),
        (date(2026, 12, 28), "3 days ago"),
        (date(2026, 11, 30), "1 month, 1 day ago"),
        (date(2026, 11, 14), "1 month, 17 days ago"),
        (date(2026, 10, 31), "2 months ago"),
        (date(2025, 12, 31), "1 year ago"),
        (date(2025, 10, 26), "1 year, 2 months, 5 days ago"),
        (date(2024, 12, 26), "2 years, 5 days ago"),
    ],
)
def test_ago_exact(then, expected):
    assert ago(then, TODAY, exact=True) == expected


def test_ago_exact_across_a_short_month():
    assert ago(date(2026, 1, 31), date(2026, 3, 1), exact=True) == "1 month, 1 day ago"
    assert ago(date(2024, 2, 29), date(2025, 3, 1), exact=True) == "1 year, 1 day ago"


def test_describe_uses_full_month_and_two_digit_day():
    assert describe("2026-12-05T12:00:00+00:00", TODAY) == "December 05, 2026 (26 days ago)"


def test_describe_can_shorten_the_month():
    described = describe("2026-12-05T12:00:00+00:00", TODAY, short=True)
    assert described == "Dec 05, 2026 (26 days ago)"
