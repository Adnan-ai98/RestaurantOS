"""Decimal money helpers. All monetary math in RestaurantOS uses Decimal, never float."""
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation

CENT = Decimal("0.01")
QTY = Decimal("0.0001")


def to_decimal(value) -> Decimal:
    if isinstance(value, float):
        raise TypeError("floats are not allowed for money or quantities")
    try:
        return value if isinstance(value, Decimal) else Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError(f"invalid decimal: {value!r}") from exc


def money(value) -> Decimal:
    return to_decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def qty(value) -> Decimal:
    return to_decimal(value).quantize(QTY, rounding=ROUND_HALF_UP)
