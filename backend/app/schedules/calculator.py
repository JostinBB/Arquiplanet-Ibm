from collections import defaultdict, deque
from collections.abc import Hashable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from typing import Literal


DependencyType = Literal["FS", "SS", "FF", "SF"]


class ScheduleCycleError(ValueError):
    """Raised when activity dependencies do not form a directed acyclic graph."""


@dataclass(frozen=True, slots=True)
class CalendarSpec:
    working_weekdays: frozenset[int] | set[int]
    exceptions: Mapping[date, bool]

    def __post_init__(self) -> None:
        if not self.working_weekdays <= set(range(7)):
            raise ValueError("Los días laborables deben estar entre lunes (0) y domingo (6).")
        if not self.working_weekdays and not any(self.exceptions.values()):
            raise ValueError("El calendario debe tener al menos un día laborable.")


@dataclass(frozen=True, slots=True)
class ActivitySpec:
    activity_id: Hashable
    duration_days: int

    def __post_init__(self) -> None:
        if self.duration_days < 0:
            raise ValueError("La duración no puede ser negativa.")


@dataclass(frozen=True, slots=True)
class DependencySpec:
    predecessor_id: Hashable
    successor_id: Hashable
    dependency_type: DependencyType = "FS"
    lag_days: int = 0

    def __post_init__(self) -> None:
        if self.predecessor_id == self.successor_id:
            raise ScheduleCycleError("Una actividad no puede depender de sí misma.")
        if self.dependency_type not in {"FS", "SS", "FF", "SF"}:
            raise ValueError("El tipo de dependencia debe ser FS, SS, FF o SF.")


@dataclass(frozen=True, slots=True)
class CpmActivityResult:
    activity_id: Hashable
    early_start: date
    early_finish: date
    late_start: date
    late_finish: date
    total_float_days: int
    is_critical: bool


@dataclass(frozen=True, slots=True)
class ForecastActivitySpec:
    activity_id: Hashable
    planned_duration_days: int | None
    actual_start: date | None = None
    actual_finish: date | None = None
    remaining_duration_days: int | None = None
    status: str = "not_started"

    def __post_init__(self) -> None:
        if self.planned_duration_days is not None and self.planned_duration_days < 0:
            raise ValueError("La duración planificada no puede ser negativa.")
        if self.remaining_duration_days is not None and self.remaining_duration_days < 0:
            raise ValueError("La duración restante no puede ser negativa.")


@dataclass(frozen=True, slots=True)
class ForecastActivityResult:
    activity_id: Hashable
    actual_start: date | None
    actual_finish: date | None
    forecast_start: date | None
    forecast_finish: date | None
    remaining_duration_days: int
    calendar_source: str
    warning_codes: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ScheduleForecastResult:
    status_date: date
    projected_finish: date | None
    activities: Mapping[Hashable, ForecastActivityResult]
    warning_codes: tuple[str, ...]


def duration_days(
    quantity: Decimal,
    daily_productivity: Decimal | None,
    crews: int,
) -> int | None:
    if daily_productivity is None:
        return None
    if quantity <= 0 or daily_productivity <= 0 or crews <= 0:
        raise ValueError("Cantidad, rendimiento y cuadrillas deben ser positivos.")
    duration = quantity / (daily_productivity * Decimal(crews))
    return int(duration.to_integral_value(rounding=ROUND_CEILING))


def is_working_day(value: date, calendar: CalendarSpec) -> bool:
    exception = calendar.exceptions.get(value)
    if exception is not None:
        return exception
    return value.weekday() in calendar.working_weekdays


def _nearest_working_day(value: date, direction: int, calendar: CalendarSpec) -> date:
    current = value
    for _ in range(3660):
        if is_working_day(current, calendar):
            return current
        current += timedelta(days=direction)
    raise ValueError("El calendario no contiene días laborables en el rango permitido.")


def add_working_days(value: date, days: int, calendar: CalendarSpec) -> date:
    direction = 1 if days >= 0 else -1
    current = _nearest_working_day(value, direction, calendar)
    remaining = abs(days)
    while remaining:
        current += timedelta(days=direction)
        if is_working_day(current, calendar):
            remaining -= 1
    return current


def _topological_order(
    activity_ids: Iterable[Hashable], dependencies: Iterable[DependencySpec]
) -> list[Hashable]:
    ordered_ids = list(dict.fromkeys(activity_ids))
    known = set(ordered_ids)
    indegree = {activity_id: 0 for activity_id in ordered_ids}
    successors: dict[Hashable, list[Hashable]] = defaultdict(list)

    for dependency in dependencies:
        if dependency.predecessor_id not in known or dependency.successor_id not in known:
            raise ValueError("Todas las dependencias deben referir actividades del cronograma.")
        indegree[dependency.successor_id] += 1
        successors[dependency.predecessor_id].append(dependency.successor_id)

    ready = deque(sorted((key for key, value in indegree.items() if value == 0), key=str))
    result: list[Hashable] = []
    while ready:
        current = ready.popleft()
        result.append(current)
        for successor in sorted(successors[current], key=str):
            indegree[successor] -= 1
            if indegree[successor] == 0:
                ready.append(successor)

    if len(result) != len(ordered_ids):
        raise ScheduleCycleError("Las dependencias crean un ciclo en el cronograma.")
    return result


def validate_acyclic(dependencies: Iterable[DependencySpec]) -> None:
    edges = list(dependencies)
    activity_ids = {
        endpoint
        for edge in edges
        for endpoint in (edge.predecessor_id, edge.successor_id)
    }
    _topological_order(activity_ids, edges)


def _forward_candidate(
    dependency: DependencySpec,
    starts: Mapping[Hashable, int],
    spans: Mapping[Hashable, int],
    durations: Mapping[Hashable, int],
) -> int:
    predecessor_start = starts[dependency.predecessor_id]
    predecessor_span = spans[dependency.predecessor_id]
    successor_span = spans[dependency.successor_id]
    lag = dependency.lag_days
    if dependency.dependency_type == "FS":
        return predecessor_start + durations[dependency.predecessor_id] + lag
    if dependency.dependency_type == "SS":
        return predecessor_start + lag
    if dependency.dependency_type == "FF":
        return predecessor_start + predecessor_span + lag - successor_span
    return predecessor_start + lag - successor_span


def _backward_bound(
    dependency: DependencySpec,
    latest_starts: Mapping[Hashable, int],
    spans: Mapping[Hashable, int],
    durations: Mapping[Hashable, int],
) -> int:
    successor_start = latest_starts[dependency.successor_id]
    predecessor_span = spans[dependency.predecessor_id]
    successor_span = spans[dependency.successor_id]
    lag = dependency.lag_days
    if dependency.dependency_type == "FS":
        return successor_start - durations[dependency.predecessor_id] - lag
    if dependency.dependency_type == "SS":
        return successor_start - lag
    if dependency.dependency_type == "FF":
        return successor_start + successor_span - lag - predecessor_span
    return successor_start + successor_span - lag


def calculate_cpm(
    activities: Iterable[ActivitySpec],
    dependencies: Iterable[DependencySpec],
    *,
    start_date: date,
    calendar: CalendarSpec,
) -> dict[Hashable, CpmActivityResult]:
    activity_list = list(activities)
    dependency_list = list(dependencies)
    activity_map = {activity.activity_id: activity for activity in activity_list}
    if len(activity_map) != len(activity_list):
        raise ValueError("Las actividades del cálculo no pueden estar duplicadas.")
    if not activity_map:
        return {}

    order = _topological_order(activity_map, dependency_list)
    spans = {
        activity_id: max(activity.duration_days - 1, 0)
        for activity_id, activity in activity_map.items()
    }
    durations = {
        activity_id: activity.duration_days
        for activity_id, activity in activity_map.items()
    }
    incoming: dict[Hashable, list[DependencySpec]] = defaultdict(list)
    outgoing: dict[Hashable, list[DependencySpec]] = defaultdict(list)
    for dependency in dependency_list:
        incoming[dependency.successor_id].append(dependency)
        outgoing[dependency.predecessor_id].append(dependency)

    early_starts: dict[Hashable, int] = {}
    for activity_id in order:
        candidates = [
            _forward_candidate(dependency, early_starts, spans, durations)
            for dependency in incoming[activity_id]
        ]
        early_starts[activity_id] = max([0, *candidates])

    project_finish = max(
        early_starts[activity_id] + spans[activity_id] for activity_id in activity_map
    )
    latest_starts = {
        activity_id: project_finish - spans[activity_id] for activity_id in activity_map
    }
    for activity_id in reversed(order):
        bounds = [
            _backward_bound(dependency, latest_starts, spans, durations)
            for dependency in outgoing[activity_id]
        ]
        if bounds:
            latest_starts[activity_id] = min(latest_starts[activity_id], *bounds)

    normalized_start = add_working_days(start_date, 0, calendar)
    results: dict[Hashable, CpmActivityResult] = {}
    for activity_id in order:
        early_start_offset = early_starts[activity_id]
        early_finish_offset = early_start_offset + spans[activity_id]
        late_start_offset = latest_starts[activity_id]
        late_finish_offset = late_start_offset + spans[activity_id]
        total_float = late_start_offset - early_start_offset
        if total_float < 0:
            raise ValueError("El cronograma contiene restricciones incompatibles.")
        results[activity_id] = CpmActivityResult(
            activity_id=activity_id,
            early_start=add_working_days(normalized_start, early_start_offset, calendar),
            early_finish=add_working_days(normalized_start, early_finish_offset, calendar),
            late_start=add_working_days(normalized_start, late_start_offset, calendar),
            late_finish=add_working_days(normalized_start, late_finish_offset, calendar),
            total_float_days=total_float,
            is_critical=total_float == 0,
        )
    return results


def _forecast_finish(
    start: date, duration_days: int, calendar: CalendarSpec
) -> date:
    if duration_days <= 0:
        return start
    return add_working_days(start, duration_days - 1, calendar)


def calculate_forecast(
    activities: Iterable[ForecastActivitySpec],
    dependencies: Iterable[DependencySpec],
    *,
    status_date: date,
    default_calendar: CalendarSpec,
    calendars_by_activity: Mapping[Hashable, CalendarSpec],
) -> ScheduleForecastResult:
    activity_list = list(activities)
    dependency_list = list(dependencies)
    activity_map = {activity.activity_id: activity for activity in activity_list}
    if len(activity_map) != len(activity_list):
        raise ValueError("Las actividades del pronóstico no pueden estar duplicadas.")
    order = _topological_order(activity_map, dependency_list)
    incoming: dict[Hashable, list[DependencySpec]] = defaultdict(list)
    for dependency in dependency_list:
        incoming[dependency.successor_id].append(dependency)

    results: dict[Hashable, ForecastActivityResult] = {}
    global_warnings: list[str] = []
    for activity_id in order:
        activity = activity_map[activity_id]
        calendar = calendars_by_activity.get(activity_id, default_calendar)
        calendar_source = "activity" if activity_id in calendars_by_activity else "schedule"
        warnings: list[str] = []
        remaining = activity.remaining_duration_days
        if remaining is None:
            remaining = activity.planned_duration_days
        if remaining is None:
            remaining = 0
            warnings.append("MISSING_REMAINING_ESTIMATE")

        if activity.actual_finish is not None or activity.status == "completed":
            start = activity.actual_start or activity.actual_finish
            finish = activity.actual_finish or start
            remaining = 0
        elif activity.actual_start is not None or activity.status in {"in_progress", "suspended"}:
            start = activity.actual_start
            if activity.status == "suspended":
                finish = None
                warnings.append("ACTIVITY_SUSPENDED")
            else:
                remaining_start = add_working_days(
                    status_date + timedelta(days=1), 0, calendar
                )
                finish = _forecast_finish(remaining_start, remaining, calendar)
        else:
            candidate = add_working_days(status_date + timedelta(days=1), 0, calendar)
            for dependency in incoming[activity_id]:
                predecessor = results[dependency.predecessor_id]
                if dependency.dependency_type in {"FS", "FF"}:
                    anchor = predecessor.forecast_finish
                else:
                    anchor = predecessor.forecast_start
                if anchor is None:
                    warnings.append("PREDECESSOR_FORECAST_MISSING")
                    continue
                if dependency.dependency_type == "FS":
                    dependency_candidate = add_working_days(
                        anchor + timedelta(days=1), dependency.lag_days, calendar
                    )
                elif dependency.dependency_type == "SS":
                    dependency_candidate = add_working_days(
                        anchor, dependency.lag_days, calendar
                    )
                elif dependency.dependency_type == "FF":
                    required_finish = add_working_days(anchor, dependency.lag_days, calendar)
                    dependency_candidate = add_working_days(
                        required_finish, -max(remaining - 1, 0), calendar
                    )
                else:  # SF
                    required_finish = add_working_days(anchor, dependency.lag_days, calendar)
                    dependency_candidate = add_working_days(
                        required_finish, -max(remaining - 1, 0), calendar
                    )
                candidate = max(candidate, dependency_candidate)
            start = candidate
            finish = _forecast_finish(start, remaining, calendar)

        if activity.actual_start is not None:
            for dependency in incoming[activity_id]:
                predecessor = results[dependency.predecessor_id]
                if (
                    dependency.dependency_type == "FS"
                    and predecessor.forecast_finish is not None
                    and activity.actual_start <= predecessor.forecast_finish
                ):
                    warnings.append("ACTUAL_LOGIC_CONFLICT")
        global_warnings.extend(warnings)
        results[activity_id] = ForecastActivityResult(
            activity_id=activity_id,
            actual_start=activity.actual_start,
            actual_finish=activity.actual_finish,
            forecast_start=start,
            forecast_finish=finish,
            remaining_duration_days=remaining,
            calendar_source=calendar_source,
            warning_codes=tuple(dict.fromkeys(warnings)),
        )

    finishes = [
        result.forecast_finish for result in results.values() if result.forecast_finish is not None
    ]
    return ScheduleForecastResult(
        status_date=status_date,
        projected_finish=max(finishes) if finishes else None,
        activities=results,
        warning_codes=tuple(dict.fromkeys(global_warnings)),
    )


def calculate_ppc(completed: int, not_completed: int) -> Decimal | None:
    if completed < 0 or not_completed < 0:
        raise ValueError("Los conteos de compromisos no pueden ser negativos.")
    denominator = completed + not_completed
    if denominator == 0:
        return None
    return (
        Decimal(100) * Decimal(completed) / Decimal(denominator)
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
