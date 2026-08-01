from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.costs.calculator import component_total, item_total, percentage_total


def test_component_rounds_half_up():
    assert component_total(625, Decimal("0.333000"), Decimal("0.050000")) == 219


def test_budget_item_uses_decimal_quantity():
    assert item_total(11832, Decimal("2.750000")) == 32538


def test_percentage_uses_decimal_rate():
    assert percentage_total(3196527, Decimal("0.130000")) == 415549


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
