from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase
from rest_framework.test import APIClient

from raw_materials.models import RawMaterial
from raw_materials.units import convert, normalise_unit
from users.models import User


def material(**kw):
    data = dict(material_name="Resin", chemical_identity="Polyester", material_category="CHEMICAL",
                base_unit="KG", minimum_quantity=Decimal("20"), reorder_quantity=Decimal("50"))
    data.update(kw)
    return RawMaterial.objects.create(**data)


class UnitConversionTests(TestCase):

    def test_same_dimension_constants(self):
        self.assertEqual(convert(Decimal("1500"), "GRAM", "KG"), Decimal("1.5"))
        self.assertEqual(convert(Decimal("2"), "LITRE", "ML"), Decimal("2000"))
        self.assertEqual(convert(Decimal("5"), "CC", "ML"), Decimal("5"))
        self.assertEqual(normalise_unit(" kgs "), "KG")

    def test_weight_volume_needs_factor_from_master(self):
        resin = material()
        with self.assertRaisesMessage(ValidationError, "KG per litre"):
            convert(1, "LITRE", "KG", resin)
        resin.kg_per_litre = Decimal("1.2")
        self.assertEqual(convert(Decimal("10"), "LITRE", "KG", resin), Decimal("12.0"))
        self.assertEqual(convert(Decimal("600"), "GRAM", "ML", resin), Decimal("500"))

    def test_unknown_unit(self):
        with self.assertRaises(ValidationError):
            normalise_unit("BUCKET")


class RawMaterialMasterTests(TestCase):

    def setUp(self):
        user = User.objects.create_user(email="mgr@rm.test", password="pw-123456", role="manager")
        self.client = APIClient()
        self.client.force_authenticate(user=user)

    def payload(self, **kw):
        data = {"material_name": "Pigment", "chemical_identity": "Titanium dioxide",
                "material_category": "CHEMICAL", "base_unit": "KG",
                "minimum_quantity": "5", "reorder_quantity": "25"}
        data.update(kw)
        return data

    def test_minimum_stock_and_moq_required_on_create(self):
        for missing in ("minimum_quantity", "reorder_quantity"):
            data = self.payload()
            data.pop(missing)
            res = self.client.post("/api/raw-materials/", data, format="json")
            self.assertEqual(res.status_code, 400, missing)
            self.assertIn(missing, res.data)

    def test_moq_may_be_below_minimum_but_not_zero(self):
        self.assertEqual(self.client.post("/api/raw-materials/", self.payload(minimum_quantity="30", reorder_quantity="10"), format="json").status_code, 201)
        res = self.client.post("/api/raw-materials/", self.payload(chemical_identity="Other", reorder_quantity="0"), format="json")
        self.assertEqual(res.status_code, 400)

    def test_model_rules_run_through_the_api(self):
        self.assertEqual(self.client.post("/api/raw-materials/", self.payload(minimum_quantity="-1"), format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/raw-materials/", self.payload(kg_per_litre="0"), format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/raw-materials/", self.payload(), format="json").status_code, 201)
        # duplicate chemical identity in the same category
        self.assertEqual(self.client.post("/api/raw-materials/", self.payload(material_name="Dup"), format="json").status_code, 400)

    def test_minimum_and_moq_editable_anytime(self):
        created = self.client.post("/api/raw-materials/", self.payload(), format="json").data
        res = self.client.patch(f"/api/raw-materials/{created['id']}/", {"minimum_quantity": "8", "reorder_quantity": "40"}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        rm = RawMaterial.objects.get(pk=created["id"])
        self.assertEqual((rm.minimum_quantity, rm.reorder_quantity), (Decimal("8"), Decimal("40")))
