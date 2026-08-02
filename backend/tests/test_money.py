from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.costs import calculator
from app.costs.calculator import component_total, item_total, percentage_total


def test_component_rounds_half_up():
    assert component_total(625, Decimal("0.333000"), Decimal("0.050000")) == 219


def test_budget_item_uses_decimal_quantity():
    assert item_total(11832, Decimal("2.750000")) == 32538


def test_percentage_uses_decimal_rate():
    assert percentage_total(3196527, Decimal("0.130000")) == 415549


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
    first = item_total(cents, quantity)
    second = item_total(cents, quantity)

    assert isinstance(first, int)
    assert first == second
