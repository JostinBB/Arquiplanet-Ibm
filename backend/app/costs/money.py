from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext


ONE_CENT = Decimal("1")
MAX_SAFE_CENTS = 9_007_199_254_740_991


def require_safe_cents(**values: int) -> None:
    """Require cents that remain exact in every supported API client."""
    for name, value in values.items():
        if value < 0 or value > MAX_SAFE_CENTS:
            raise ValueError(
                f"{name} debe estar en el rango seguro de 0 a {MAX_SAFE_CENTS} centavos."
            )


def round_cents(value: Decimal) -> int:
    """Round a value expressed in cents using the approved commercial rule."""
    try:
        with localcontext() as context:
            context.prec = 60
            result = int(value.quantize(ONE_CENT, rounding=ROUND_HALF_UP))
    except (InvalidOperation, OverflowError, ValueError) as exc:
        raise ValueError("El valor no se puede representar en el rango seguro de centavos.") from exc
    require_safe_cents(valor=result)
    return result


def require_non_negative(**values: int | Decimal) -> None:
    for name, value in values.items():
        if value < 0:
            raise ValueError(f"{name} no puede ser negativo")
