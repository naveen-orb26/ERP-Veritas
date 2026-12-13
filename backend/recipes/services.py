from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework.exceptions import (
    ValidationError
)

from raw_materials.units import conversion_factor, normalise_unit


# =====================================================
# VALIDATE RECIPE
# =====================================================

def validate_recipe(recipe):

    items = (
        recipe.items.all()
    )

    # ==========================================
    # MINIMUM ONE INGREDIENT
    # ==========================================

    if not items.exists():

        raise ValidationError(

            "Recipe must contain "
            "at least one ingredient."
        )

    seen_materials = set()

    for item in items:

        # ======================================
        # RAW MATERIAL REQUIRED
        # ======================================

        if not item.raw_material_id:

            raise ValidationError(

                "Raw material is required."
            )

        # ======================================
        # DUPLICATE RAW MATERIAL CHECK
        # ======================================

        if (
            item.raw_material_id
            in
            seen_materials
        ):

            raise ValidationError(

                f"Duplicate raw material "
                f"detected: "
                f"{item.raw_material.material_name}"
            )

        seen_materials.add(
            item.raw_material_id
        )

        # ======================================
        # QUANTITY VALIDATION
        # ======================================

        if item.quantity <= 0:

            raise ValidationError(

                f"Quantity must be greater "
                f"than zero for "
                f"{item.raw_material.material_name}"
            )

        # ======================================
        # UNIT VALIDATION
        # ======================================

        if not item.unit:

            raise ValidationError(

                f"Unit is required for "
                f"{item.raw_material.material_name}"
            )
        # ======================================
        # UNIT MUST CONVERT TO THE STOCK UNIT
        # ======================================
        # Store issues are made in the raw material's base unit, so the
        # recipe unit must be known and convertible (weight <-> volume
        # needs 'KG per litre' in the raw material master).

        try:

            code = normalise_unit(item.unit)

            conversion_factor(code, item.raw_material.base_unit, item.raw_material)

        except DjangoValidationError as exc:

            raise ValidationError(
                f"{item.raw_material.material_name}: {' '.join(exc.messages)}"
            )

        if code != item.unit:

            item.unit = code

            item.save(update_fields=["unit"])
