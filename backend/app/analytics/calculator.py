from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from statistics import median
from typing import Literal

from app.costs.money import require_safe_cents, round_cents


FORMULA_VERSION = "1.0"
INDEX_PLACES = Decimal("0.000001")


@dataclass(frozen=True, slots=True)
class EarnedValueSnapshot:
    bac_cents: int
    pv_cents: int
    ev_cents: int
    ac_cents: int
    sv_cents: int
    cv_cents: int
    spi: Decimal | None
    cpi: Decimal | None
    etc_cents: int | None
    eac_cents: int | None


@dataclass(frozen=True, slots=True)
class CurvePoint:
    on_date: date
    pv_cents: int
    ev_cents: int
    ac_cents: int


@dataclass(frozen=True, slots=True)
class AnalyticsAlert:
    code: str
    severity: Literal["critical", "warning", "info"]
    title: str
    message: str
    activity_id: str | None = None
    report_id: str | None = None


def safe_index(numerator: int, denominator: int) -> Decimal | None:
    if denominator <= 0:
        return None
    return (Decimal(numerator) / Decimal(denominator)).quantize(
        INDEX_PLACES, rounding=ROUND_HALF_UP
    )


def earned_value(
    bac_cents: int,
    planned_value_cents: int,
    earned_value_cents: int,
    actual_cost_cents: int,
) -> EarnedValueSnapshot:
    require_safe_cents(
        bac_cents=bac_cents,
        planned_value_cents=planned_value_cents,
        earned_value_cents=earned_value_cents,
        actual_cost_cents=actual_cost_cents,
    )
    ev_cents = min(earned_value_cents, bac_cents)
    spi = safe_index(ev_cents, planned_value_cents)
    cpi = safe_index(ev_cents, actual_cost_cents)
    etc_cents = None
    eac_cents = None
    if cpi is not None and cpi > 0:
        etc_cents = round_cents(Decimal(max(bac_cents - ev_cents, 0)) / cpi)
        eac_cents = actual_cost_cents + etc_cents
        require_safe_cents(eac_cents=eac_cents)
    return EarnedValueSnapshot(
        bac_cents=bac_cents,
        pv_cents=planned_value_cents,
        ev_cents=ev_cents,
        ac_cents=actual_cost_cents,
        sv_cents=ev_cents - planned_value_cents,
        cv_cents=ev_cents - actual_cost_cents,
        spi=spi,
        cpi=cpi,
        etc_cents=etc_cents,
        eac_cents=eac_cents,
    )


def median_recent_positive(values: Sequence[Decimal]) -> Decimal | None:
    recent = [value for value in values if value > 0][-5:]
    if len(recent) < 3:
        return None
    return Decimal(median(recent)).quantize(Decimal("0.000001"))


def productivity_alert(
    planned_productivity: Decimal | None,
    actual_daily_values: Sequence[Decimal],
) -> AnalyticsAlert | None:
    if planned_productivity is None or planned_productivity <= 0:
        return None
    observed = median_recent_positive(actual_daily_values)
    if observed is None or observed >= planned_productivity * Decimal("0.800000"):
        return None
    percent = (observed / planned_productivity * Decimal(100)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return AnalyticsAlert(
        code="LOW_PRODUCTIVITY",
        severity="warning",
        title="Rendimiento menor al plan",
        message=f"El rendimiento reciente alcanza {percent}% del planificado.",
    )


def weekly_curve(points: Iterable[CurvePoint]) -> list[CurvePoint]:
    totals: dict[date, list[int]] = defaultdict(lambda: [0, 0, 0])
    for point in points:
        week_start = point.on_date - timedelta(days=point.on_date.weekday())
        totals[week_start][0] += point.pv_cents
        totals[week_start][1] += point.ev_cents
        totals[week_start][2] += point.ac_cents
        for value in totals[week_start]:
            require_safe_cents(curve_value=value)
    return [
        CurvePoint(week_start, values[0], values[1], values[2])
        for week_start, values in sorted(totals.items())
    ]
