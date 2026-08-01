from decimal import Decimal, ROUND_HALF_UP


ONE_CENT = Decimal("1")


def round_cents(value: Decimal) -> int:
    """Round a value expressed in cents using the approved commercial rule."""
    return int(value.quantize(ONE_CENT, rounding=ROUND_HALF_UP))


def require_non_negative(**values: int | Decimal) -> None:
    for name, value in values.items():
        if value < 0:
            raise ValueError(f"{name} no puede ser negativo")
