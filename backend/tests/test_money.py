from datetime import date
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from app.apus.schemas import VersionUpdate
from app.apus.service import recalculate_version
from app.budgets.schemas import AdjustmentCreate
from app.budgets.service import _recalculate
from app.costs import calculator
from app.costs.calculator import component_total, item_total, percentage_total
from app.imports.reference_budget import _cents
from app.inventory.calculator import movement_total_cents
from app.inventory.schemas import InventoryMovementCreate
from app.resources.schemas import ResourcePriceCreate


MAX_SAFE_CENTS = 9_007_199_254_740_991


def test_component_rounds_half_up():
    assert component_total(625, Decimal("0.333000"), Decimal("0.050000")) == 219


def test_budget_item_uses_decimal_quantity():
    assert item_total(11832, Decimal("2.750000")) == 32538


def test_percentage_uses_decimal_rate():
    assert percentage_total(3196527, Decimal("0.130000")) == 415549


def _resource_price(amount_cents: int) -> ResourcePriceCreate:
    return ResourcePriceCreate(
        amount_cents=amount_cents,
        source="Proveedor",
        country_id=uuid4(),
        captured_at=date(2026, 8, 8),
        valid_from=date(2026, 8, 8),
    )


@pytest.mark.parametrize(
    "factory",
    [
        lambda value: _resource_price(value),
        lambda value: VersionUpdate(row_version=1, other_indirect_cents=value),
        lambda value: AdjustmentCreate(
            row_version=1,
            name="Ajuste fijo",
            kind="fixed",
            fixed_cents=value,
        ),
        lambda value: InventoryMovementCreate(
            warehouse_id=uuid4(),
            resource_id=uuid4(),
            quantity_delta="1.000000",
            unit_cost_cents=value,
        ),
    ],
)
def test_user_supplied_official_cents_reject_values_above_js_safe_integer(factory):
    with pytest.raises(ValidationError):
        factory(MAX_SAFE_CENTS + 1)


@pytest.mark.parametrize(
    ("function", "arguments"),
    [
        (component_total, (MAX_SAFE_CENTS, Decimal("1.000001"), Decimal("0"))),
        (item_total, (MAX_SAFE_CENTS, Decimal("2"))),
        (percentage_total, (MAX_SAFE_CENTS, Decimal("1.000001"))),
        (movement_total_cents, (MAX_SAFE_CENTS, Decimal("1.000001"))),
        (_cents, (Decimal("90071992547409.92"),)),
    ],
)
def test_derived_official_cents_reject_values_above_js_safe_integer(function, arguments):
    with pytest.raises(ValueError, match="rango seguro"):
        function(*arguments)


@pytest.mark.parametrize(
    ("function", "arguments"),
    [
        (component_total, (MAX_SAFE_CENTS + 1, Decimal("0"), Decimal("0"))),
        (item_total, (MAX_SAFE_CENTS + 1, Decimal("0"))),
        (percentage_total, (MAX_SAFE_CENTS + 1, Decimal("0"))),
        (movement_total_cents, (MAX_SAFE_CENTS + 1, Decimal("0"))),
    ],
)
def test_calculators_reject_unsafe_cent_inputs_even_when_result_is_zero(function, arguments):
    with pytest.raises(ValueError, match="rango seguro"):
        function(*arguments)


def test_exact_maximum_safe_cent_value_is_preserved():
    assert item_total(MAX_SAFE_CENTS, Decimal("1")) == MAX_SAFE_CENTS
    assert percentage_total(MAX_SAFE_CENTS, Decimal("1")) == MAX_SAFE_CENTS
    assert movement_total_cents(MAX_SAFE_CENTS, Decimal("1")) == MAX_SAFE_CENTS
    assert _cents(Decimal("90071992547409.91")) == MAX_SAFE_CENTS


def test_apu_recalculation_rejects_unsafe_direct_total():
    component = lambda: SimpleNamespace(
        unit_price_cents=(MAX_SAFE_CENTS // 2) + 1,
        consumption_coefficient=Decimal("1"),
        waste_rate=Decimal("0"),
        subtotal_cents=0,
    )
    version = SimpleNamespace(
        components=[component(), component()],
        indirect_rate=Decimal("0"),
        other_indirect_cents=0,
    )

    with pytest.raises(ValueError, match="rango seguro"):
        recalculate_version(version)


def test_apu_recalculation_rejects_unsafe_complete_price():
    version = SimpleNamespace(
        components=[SimpleNamespace(
            unit_price_cents=MAX_SAFE_CENTS,
            consumption_coefficient=Decimal("1"),
            waste_rate=Decimal("0"),
            subtotal_cents=0,
        )],
        indirect_rate=Decimal("0"),
        other_indirect_cents=1,
    )

    with pytest.raises(ValueError, match="rango seguro"):
        recalculate_version(version)


def test_budget_recalculation_rejects_unsafe_direct_total():
    item = lambda: SimpleNamespace(
        unit_price_cents=(MAX_SAFE_CENTS // 2) + 1,
        quantity=Decimal("1"),
        subtotal_cents=0,
    )
    budget = SimpleNamespace(
        sections=[SimpleNamespace(items=[item(), item()])],
        adjustments=[],
    )

    with pytest.raises(ValueError, match="rango seguro"):
        _recalculate(budget)


def test_budget_recalculation_rejects_unsafe_total_after_fixed_adjustment():
    budget = SimpleNamespace(
        sections=[SimpleNamespace(items=[SimpleNamespace(
            unit_price_cents=MAX_SAFE_CENTS,
            quantity=Decimal("1"),
            subtotal_cents=0,
        )])],
        adjustments=[SimpleNamespace(
            kind="fixed",
            fixed_cents=1,
            rate=None,
            base="direct",
            sort_order=0,
            amount_cents=0,
        )],
    )

    with pytest.raises(ValueError, match="rango seguro"):
        _recalculate(budget)


@pytest.mark.parametrize(
    ("category", "quantity", "performance", "price", "expected"),
    [
        ("equipment", Decimal("2.000000"), Decimal("0.500000"), 333, 333),
        ("labor", Decimal("0.500000"), Decimal("0.015000"), 439, 3),
        ("material", Decimal("2.500000"), None, 101, 253),
        ("transport", Decimal("1.250000"), None, 400, 500),
    ],
)
def test_excel_component_formulas(category, quantity, performance, price, expected):
    coefficient = calculator.effective_coefficient(category, quantity, performance)
    assert component_total(price, coefficient, Decimal("0.000000")) == expected


def test_excel_component_rejects_unrepresentable_coefficient():
    with pytest.raises(ValueError, match="coeficiente"):
        calculator.effective_coefficient(
            "equipment",
            Decimal("999999999999.999999"),
            Decimal("999999999999.999999"),
        )


def test_excel_coefficient_rounds_ties_half_up():
    assert calculator.effective_coefficient(
        "equipment",
        Decimal("0.000001"),
        Decimal("0.500000"),
    ) == Decimal("0.000001")


@pytest.mark.parametrize(
    ("function", "arguments"),
    [
        (component_total, (-1, Decimal("1"), Decimal("0"))),
        (component_total, (100, Decimal("-1"), Decimal("0"))),
        (component_total, (100, Decimal("1"), Decimal("-0.01"))),
        (item_total, (100, Decimal("-1"))),
        (percentage_total, (100, Decimal("-0.01"))),
    ],
)
def test_calculations_reject_negative_inputs(function, arguments):
    with pytest.raises(ValueError, match="no puede ser negativo"):
        function(*arguments)


@given(
    cents=st.integers(min_value=0, max_value=10_000_000_000),
    quantity=st.decimals(
        min_value=Decimal("0"),
        max_value=Decimal("1000000"),
        places=6,
        allow_nan=False,
        allow_infinity=False,
    ),
)
def test_item_total_is_deterministic_integer(cents, quantity):
    exact_total = Decimal(cents) * quantity
    if exact_total >= Decimal(MAX_SAFE_CENTS) + Decimal("0.5"):
        with pytest.raises(ValueError, match="rango seguro"):
            item_total(cents, quantity)
        return

    first = item_total(cents, quantity)
    second = item_total(cents, quantity)

    assert isinstance(first, int)
    assert first == second
