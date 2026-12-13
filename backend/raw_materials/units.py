"""
Unit conversion for raw materials.

Within a dimension the factors are physical constants (1 KG = 1000 GRAM,
1 LITRE = 1000 ML, 1 ML = 1 CC). Between weight and volume the factor comes
from the raw material master (`kg_per_litre`); without it the conversion is
refused with a clear message. Units are the RawMaterial.UNIT_CHOICES codes.
"""

from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError

# unit -> (dimension, factor to the dimension's base: KG or LITRE)
UNITS = {
    "KG": ("WEIGHT", Decimal("1")),
    "GRAM": ("WEIGHT", Decimal("0.001")),
    "LITRE": ("VOLUME", Decimal("1")),
    "ML": ("VOLUME", Decimal("0.001")),
    "CC": ("VOLUME", Decimal("0.001")),
}

ALIASES = {
    "KGS": "KG", "KILOGRAM": "KG", "KILOGRAMS": "KG",
    "G": "GRAM", "GM": "GRAM", "GMS": "GRAM", "GRAMS": "GRAM",
    "L": "LITRE", "LTR": "LITRE", "LITER": "LITRE", "LITRES": "LITRE", "LITERS": "LITRE",
    "MILLILITRE": "ML", "MILLILITER": "ML",
}


def normalise_unit(unit):
    code = (unit or "").strip().upper()
    code = ALIASES.get(code, code)
    if code not in UNITS:
        raise ValidationError(f"Unknown unit '{unit}'. Use one of: {', '.join(UNITS)}.")
    return code


def conversion_factor(from_unit, to_unit, raw_material=None):
    """Multiply a quantity in `from_unit` by this to get `to_unit`."""
    src, dst = normalise_unit(from_unit), normalise_unit(to_unit)
    src_dim, src_factor = UNITS[src]
    dst_dim, dst_factor = UNITS[dst]
    if src_dim == dst_dim:
        return src_factor / dst_factor

    density = getattr(raw_material, "kg_per_litre", None)
    name = getattr(raw_material, "material_code", None) or "this material"
    if not density:
        raise ValidationError(
            f"Cannot convert {src} to {dst} for {name}: set 'KG per litre' in its raw material master."
        )
    density = Decimal(density)
    if src_dim == "VOLUME":  # volume -> litres -> kg -> target weight unit
        return src_factor * density / dst_factor
    return src_factor / density / dst_factor  # weight -> kg -> litres -> target volume unit


# Stock quantities are stored with 4 decimal places.
STOCK_PLACES = Decimal("0.0001")


def convert(quantity, from_unit, to_unit, raw_material=None):
    value = Decimal(str(quantity)) * conversion_factor(from_unit, to_unit, raw_material)
    return value.quantize(STOCK_PLACES, rounding=ROUND_HALF_UP)
