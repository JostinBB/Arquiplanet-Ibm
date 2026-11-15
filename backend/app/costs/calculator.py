from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

from app.costs.money import require_non_negative, require_safe_cents, round_cents


def effective_coefficient(
    category: str,
    quantity: Decimal,
    performance: Decimal | None,
) -> Decimal:
    require_non_negative(cantidad=quantity)
    if category in {"equipment", "labor"}:
        if performance is None or performance <= 0:
            raise ValueError("Equipo y mano de obra requieren rendimiento positivo.")
        try:
            with localcontext() as context:
                context.prec = 42
                coefficient = (quantity * performance).quantize(
                    Decimal("0.000001"),
                    rounding=ROUND_HALF_UP,
                )
        except InvalidOperation as error:
            raise ValueError("El coeficiente calculado no es representable.") from error
        if coefficient.adjusted() > 11:
            raise ValueError("El coeficiente calculado no es representable.")
        return coefficient
    return quantity


def component_total(
    unit_price_cents: int,
    coefficient: Decimal,
    waste_rate: Decimal,
) -> int:
    require_non_negative(
        precio=unit_price_cents,
        coeficiente=coefficient,
        desperdicio=waste_rate,
    )
    require_safe_cents(precio=unit_price_cents)
    with localcontext() as context:
        context.prec = 60
        effective_quantity = coefficient * (Decimal("1") + waste_rate)
        total = Decimal(unit_price_cents) * effective_quantity
    return round_cents(total)


def item_total(unit_price_cents: int, quantity: Decimal) -> int:
    require_non_negative(precio=unit_price_cents, cantidad=quantity)
    require_safe_cents(precio=unit_price_cents)
    with localcontext() as context:
        context.prec = 60
        total = Decimal(unit_price_cents) * quantity
    return round_cents(total)


def percentage_total(base_cents: int, rate: Decimal) -> int:
    require_non_negative(base=base_cents, tasa=rate)
    require_safe_cents(base=base_cents)
    with localcontext() as context:
        context.prec = 60
        total = Decimal(base_cents) * rate
    return round_cents(total)
