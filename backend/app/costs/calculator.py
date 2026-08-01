from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, localcontext

from app.costs.money import require_non_negative, round_cents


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
    effective_quantity = coefficient * (Decimal("1") + waste_rate)
    return round_cents(Decimal(unit_price_cents) * effective_quantity)


def item_total(unit_price_cents: int, quantity: Decimal) -> int:
    require_non_negative(precio=unit_price_cents, cantidad=quantity)
    return round_cents(Decimal(unit_price_cents) * quantity)


def percentage_total(base_cents: int, rate: Decimal) -> int:
    require_non_negative(base=base_cents, tasa=rate)
    return round_cents(Decimal(base_cents) * rate)
