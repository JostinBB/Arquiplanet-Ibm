from decimal import Decimal

from app.costs.money import require_non_negative, round_cents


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
