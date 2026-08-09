from decimal import Decimal, localcontext

from app.costs.money import require_safe_cents, round_cents


SIX_PLACES = Decimal("0.000001")


def normalize_quantity(value: Decimal) -> Decimal:
    if not value.is_finite() or value == 0:
        raise ValueError("La cantidad debe ser distinta de cero y tener mÃ¡ximo seis decimales.")
    try:
        normalized = value.quantize(SIX_PLACES)
    except Exception as exc:
        raise ValueError(
            "La cantidad debe ser distinta de cero y tener mÃ¡ximo seis decimales."
        ) from exc
    if normalized != value:
        raise ValueError("La cantidad debe ser distinta de cero y tener mÃ¡ximo seis decimales.")
    return normalized


def movement_total_cents(unit_cost_cents: int, quantity_delta: Decimal) -> int:
    require_safe_cents(costo_unitario=unit_cost_cents)
    with localcontext() as context:
        context.prec = 60
        total = Decimal(unit_cost_cents) * abs(quantity_delta)
    return round_cents(total)
