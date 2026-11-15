from datetime import date
from decimal import Decimal

from app.analytics.calculator import (
    CurvePoint,
    earned_value,
    median_recent_positive,
    productivity_alert,
    weekly_curve,
)


def test_earned_value_is_exact_and_forecast_uses_cost_efficiency():
    snapshot = earned_value(
        bac_cents=100_000,
        planned_value_cents=50_000,
        earned_value_cents=60_000,
        actual_cost_cents=75_000,
    )

    assert snapshot.sv_cents == 10_000
    assert snapshot.cv_cents == -15_000
    assert snapshot.spi == Decimal("1.200000")
    assert snapshot.cpi == Decimal("0.800000")
    assert snapshot.etc_cents == 50_000
    assert snapshot.eac_cents == 125_000


def test_empty_denominators_are_none_not_zero_or_infinity():
    snapshot = earned_value(100_000, 0, 0, 0)
    assert snapshot.spi is None
    assert snapshot.cpi is None
    assert snapshot.etc_cents is None
    assert snapshot.eac_cents is None


def test_earned_value_is_capped_at_approved_scope():
    snapshot = earned_value(100_000, 50_000, 150_000, 90_000)
    assert snapshot.ev_cents == 100_000


def test_productivity_alert_requires_three_positive_observations():
    assert productivity_alert(Decimal("10"), [Decimal("7"), Decimal("7")]) is None
    alert = productivity_alert(
        Decimal("10"), [Decimal("7"), Decimal("8"), Decimal("7")]
    )
    assert alert is not None
    assert alert.code == "LOW_PRODUCTIVITY"
    assert alert.severity == "warning"


def test_recent_productivity_uses_median_of_last_five_positive_days():
    assert median_recent_positive(
        [Decimal("99"), Decimal("4"), Decimal("8"), Decimal("6"), Decimal("5"), Decimal("7")]
    ) == Decimal("6.000000")
    assert median_recent_positive([Decimal("4"), Decimal("0")]) is None


def test_curve_aggregates_by_iso_week_without_losing_exact_cents():
    points = weekly_curve([
        CurvePoint(date(2026, 8, 3), 100, 80, 70),
        CurvePoint(date(2026, 8, 5), 150, 120, 110),
        CurvePoint(date(2026, 8, 10), 200, 180, 175),
    ])
    assert [(point.on_date, point.pv_cents, point.ev_cents, point.ac_cents) for point in points] == [
        (date(2026, 8, 3), 250, 200, 180),
        (date(2026, 8, 10), 200, 180, 175),
    ]
