from datetime import date
from decimal import Decimal

import pytest

from app.schedules.calculator import (
    ActivitySpec,
    CalendarSpec,
    DependencySpec,
    ScheduleCycleError,
    add_working_days,
    calculate_cpm,
    calculate_ppc,
    duration_days,
    validate_acyclic,
)


WEEKDAYS = frozenset({0, 1, 2, 3, 4})


def test_duration_rounds_up_and_missing_productivity_stays_missing():
    assert duration_days(Decimal("10"), Decimal("3"), 1) == 4
    assert duration_days(Decimal("10"), None, 1) is None
    assert duration_days(Decimal("12"), Decimal("3"), 2) == 2


@pytest.mark.parametrize(
    ("quantity", "productivity", "crews"),
    (
        (Decimal("0"), Decimal("1"), 1),
        (Decimal("1"), Decimal("0"), 1),
        (Decimal("1"), Decimal("1"), 0),
    ),
)
def test_duration_rejects_nonpositive_inputs(quantity, productivity, crews):
    with pytest.raises(ValueError, match="positivos"):
        duration_days(quantity, productivity, crews)


def test_calendar_skips_weekends_and_explicit_exception():
    calendar = CalendarSpec(
        working_weekdays=WEEKDAYS,
        exceptions={date(2026, 8, 10): False},
    )

    assert add_working_days(date(2026, 8, 7), 2, calendar) == date(2026, 8, 12)


def test_calendar_can_make_a_weekend_an_explicit_working_day():
    calendar = CalendarSpec(
        working_weekdays=WEEKDAYS,
        exceptions={date(2026, 8, 8): True},
    )

    assert add_working_days(date(2026, 8, 7), 1, calendar) == date(2026, 8, 8)


def test_cycle_is_rejected():
    edges = [
        DependencySpec("a", "b", "FS", 0),
        DependencySpec("b", "a", "FS", 0),
    ]

    with pytest.raises(ScheduleCycleError):
        validate_acyclic(edges)


@pytest.mark.parametrize(
    ("dependency_type", "lag_days", "expected_successor_start"),
    (
        ("FS", 0, date(2026, 8, 13)),
        ("SS", 1, date(2026, 8, 11)),
        ("FF", 0, date(2026, 8, 11)),
        ("SF", 3, date(2026, 8, 12)),
    ),
)
def test_cpm_supports_all_dependency_types(
    dependency_type, lag_days, expected_successor_start
):
    calendar = CalendarSpec(working_weekdays=WEEKDAYS, exceptions={})
    activities = [ActivitySpec("a", 3), ActivitySpec("b", 2)]
    dependencies = [DependencySpec("a", "b", dependency_type, lag_days)]

    results = calculate_cpm(
        activities,
        dependencies,
        start_date=date(2026, 8, 10),
        calendar=calendar,
    )

    assert results["b"].early_start == expected_successor_start


def test_cpm_applies_working_day_lag_and_exception():
    calendar = CalendarSpec(
        working_weekdays=WEEKDAYS,
        exceptions={date(2026, 8, 14): False},
    )
    activities = [ActivitySpec("a", 3), ActivitySpec("b", 1)]

    results = calculate_cpm(
        activities,
        [DependencySpec("a", "b", "FS", 1)],
        start_date=date(2026, 8, 10),
        calendar=calendar,
    )

    assert results["b"].early_start == date(2026, 8, 17)


def test_zero_day_milestone_fs_starts_successor_the_same_day():
    calendar = CalendarSpec(working_weekdays=WEEKDAYS, exceptions={})

    results = calculate_cpm(
        [ActivitySpec("milestone", 0), ActivitySpec("task", 1)],
        [DependencySpec("milestone", "task", "FS", 0)],
        start_date=date(2026, 8, 10),
        calendar=calendar,
    )

    assert results["milestone"].early_start == date(2026, 8, 10)
    assert results["milestone"].early_finish == date(2026, 8, 10)
    assert results["task"].early_start == date(2026, 8, 10)


def test_one_day_activity_fs_starts_successor_next_working_day():
    calendar = CalendarSpec(working_weekdays=WEEKDAYS, exceptions={})

    results = calculate_cpm(
        [ActivitySpec("one-day", 1), ActivitySpec("successor", 1)],
        [DependencySpec("one-day", "successor", "FS", 0)],
        start_date=date(2026, 8, 10),
        calendar=calendar,
    )

    assert results["successor"].early_start == date(2026, 8, 11)


def test_cpm_marks_only_the_zero_slack_path_as_critical():
    calendar = CalendarSpec(working_weekdays=WEEKDAYS, exceptions={})
    activities = [
        ActivitySpec("start", 1),
        ActivitySpec("long", 4),
        ActivitySpec("short", 2),
        ActivitySpec("finish", 1),
    ]
    dependencies = [
        DependencySpec("start", "long", "FS", 0),
        DependencySpec("start", "short", "FS", 0),
        DependencySpec("long", "finish", "FS", 0),
        DependencySpec("short", "finish", "FS", 0),
    ]

    results = calculate_cpm(
        activities,
        dependencies,
        start_date=date(2026, 8, 10),
        calendar=calendar,
    )

    assert {key for key, value in results.items() if value.is_critical} == {
        "start",
        "long",
        "finish",
    }
    assert results["short"].total_float_days == 2


def test_ppc_is_exact_and_excludes_an_empty_denominator():
    assert calculate_ppc(3, 1) == Decimal("75.00")
    assert calculate_ppc(2, 1) == Decimal("66.67")
    assert calculate_ppc(0, 0) is None


def test_ppc_rejects_negative_counts():
    with pytest.raises(ValueError, match="negativos"):
        calculate_ppc(-1, 0)
