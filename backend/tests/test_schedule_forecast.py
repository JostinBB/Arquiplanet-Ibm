from datetime import date

from app.schedules.calculator import (
    CalendarSpec,
    DependencySpec,
    ForecastActivitySpec,
    calculate_forecast,
)


WEEKDAYS = CalendarSpec(
    working_weekdays=frozenset({0, 1, 2, 3, 4}), exceptions={}
)


def test_forecast_freezes_actuals_and_reschedules_remaining_work():
    result = calculate_forecast(
        activities=[
            ForecastActivitySpec(
                "done",
                5,
                actual_start=date(2026, 8, 3),
                actual_finish=date(2026, 8, 7),
                status="completed",
            ),
            ForecastActivitySpec(
                "active",
                4,
                actual_start=date(2026, 8, 10),
                remaining_duration_days=2,
                status="in_progress",
            ),
            ForecastActivitySpec("future", 3),
        ],
        dependencies=[
            DependencySpec("done", "active"),
            DependencySpec("active", "future"),
        ],
        status_date=date(2026, 8, 11),
        default_calendar=WEEKDAYS,
        calendars_by_activity={},
    )

    assert result.activities["done"].forecast_finish == date(2026, 8, 7)
    assert result.activities["active"].forecast_start == date(2026, 8, 10)
    assert result.activities["active"].forecast_finish == date(2026, 8, 13)
    assert result.activities["future"].forecast_start == date(2026, 8, 14)
    assert result.projected_finish == date(2026, 8, 18)


def test_forecast_uses_activity_calendar_override():
    saturday_calendar = CalendarSpec(
        working_weekdays=frozenset({0, 1, 2, 3, 4, 5}), exceptions={}
    )
    result = calculate_forecast(
        activities=[ForecastActivitySpec("weekend", 2)],
        dependencies=[],
        status_date=date(2026, 8, 7),
        default_calendar=WEEKDAYS,
        calendars_by_activity={"weekend": saturday_calendar},
    )
    assert result.activities["weekend"].forecast_start == date(2026, 8, 8)
    assert result.activities["weekend"].forecast_finish == date(2026, 8, 10)
    assert result.activities["weekend"].calendar_source == "activity"
