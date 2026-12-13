"""
Job card materials: recipe copy, proportional scaling (+/- quantity or %),
store issue/return through the stock engine, and shortage alerts.
"""

from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from alerts.models import Alert
from inventory.models import StockLedger, Warehouse
from inventory.stock import move_stock, raw_material_stock
from product_master.models import Product
from production.models import JobCardMaterial, Production, ProductionRequest
from raw_materials.models import MaterialSource, RawMaterial, RawMaterialInventory
from recipes.models import Recipe, RecipeItem
from sampling.models import DevelopmentSample
from users.models import User
from vendors.models import Vendor


class MaterialFixture(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_user(email="store@mat.test", password="pw-123456", role="staff")
        vendor = Vendor.objects.create(vendor_code="V-MAT", vendor_name="Mat Chem", state="Karnataka")
        vendor2 = Vendor.objects.create(vendor_code="V-MAT2", vendor_name="Second Chem", state="Karnataka")
        cls.resin = RawMaterial.objects.create(
            material_code="RM-M-RESIN", material_name="Resin", chemical_identity="Polyester resin",
            base_unit="KG", minimum_quantity=Decimal("1"), reorder_quantity=Decimal("50"),
        )
        cls.hardener = RawMaterial.objects.create(
            material_code="RM-M-HARD", material_name="Hardener", chemical_identity="MEKP",
            base_unit="KG", minimum_quantity=Decimal("0"), reorder_quantity=Decimal("5"),
            kg_per_litre=Decimal("1.2"),
        )
        cls.resin_a = MaterialSource.objects.create(sm_code="SM-M-R1", raw_material=cls.resin, vendor=vendor)
        cls.resin_b = MaterialSource.objects.create(sm_code="SM-M-R2", raw_material=cls.resin, vendor=vendor2)
        cls.hard_a = MaterialSource.objects.create(sm_code="SM-M-H1", raw_material=cls.hardener, vendor=vendor)
        cls.store = Warehouse.objects.create(warehouse_name="Store", warehouse_code="WH-M", warehouse_type="RAW_MATERIAL")

        sample = DevelopmentSample.objects.create(
            reference_code="VRT-BTN-MAT", mid_code="BTN", product_name="Mat Button", category="BUTTON",
            size_or_variant="24L", color="White",
        )
        recipe = Recipe.objects.create(development_sample=sample)
        RecipeItem.objects.create(recipe=recipe, raw_material=cls.resin, quantity=Decimal("10"), unit="KG")
        # Recipe in millilitres, stock in KG: converted with KG per litre.
        RecipeItem.objects.create(recipe=recipe, raw_material=cls.hardener, quantity=Decimal("500"), unit="ML")
        cls.product = Product.objects.create(
            sr_number="SR-MAT-01", product_name="Mat Button", category="BUTTON", size_or_variant="24L",
            color="White", default_units_per_packet=50, development_sample=sample,
        )

    def setUp(self):
        self.client = APIClient()
        self.client.force_authenticate(user=self.staff)

    def job_card(self, number="JC-MAT-1"):
        request = ProductionRequest.objects.create(source_type="MANUAL", product=self.product, requested_quantity=100)
        job = Production.objects.create(
            job_card_number=number, production_request=request, product=self.product,
            planned_quantity=100, created_by=self.staff,
        )
        job.generate_materials()
        return job

    def line(self, job, material):
        return job.materials.get(raw_material=material)

    def stock(self, source):
        row = RawMaterialInventory.objects.filter(warehouse=self.store, material_source=source).first()
        return row.current_quantity if row else Decimal("0")

    def add(self, source, quantity):
        move_stock(warehouse=self.store, material_source=source, movement_type="OPENING", quantity=quantity, user=None)


class ScalingTests(MaterialFixture):

    def test_recipe_copied_exactly(self):
        job = self.job_card()
        resin = self.line(job, self.resin)
        self.assertEqual((resin.recipe_quantity, resin.required_quantity, resin.unit), (Decimal("10"), Decimal("10"), "KG"))
        rows = {row["material_name"]: row for row in self.client.get(f"/api/production/{job.id}/materials/").json()["lines"]}
        self.assertEqual(rows["Hardener"]["from_store"], "0.6000")  # 500 ML x 1.2 KG/L
        self.assertEqual(rows["Resin"]["to_issue"], "10.0000")

    def test_quantity_change_scales_every_line_in_proportion(self):
        job = self.job_card()
        anchor = self.line(job, self.resin)
        res = self.client.post(f"/api/production/{job.id}/scale-materials/",
                               {"anchor": anchor.id, "mode": "quantity", "value": "2.5"}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(res.data["percent"], "25.00")
        self.assertEqual(self.line(job, self.resin).required_quantity, Decimal("12.5"))
        self.assertEqual(self.line(job, self.hardener).required_quantity, Decimal("625"))
        self.assertEqual(self.line(job, self.hardener).recipe_quantity, Decimal("500"))  # recipe kept

    def test_percent_change_and_preview_saves_nothing(self):
        job = self.job_card()
        anchor = self.line(job, self.resin)
        res = self.client.post(f"/api/production/{job.id}/scale-materials/",
                               {"anchor": anchor.id, "mode": "percent", "value": "-20", "preview": True}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual({row["material_name"]: row["to"] for row in res.data["lines"]},
                         {"Resin": "8.0000", "Hardener": "400.0000"})
        self.assertEqual(self.line(job, self.resin).required_quantity, Decimal("10"))
        self.client.post(f"/api/production/{job.id}/scale-materials/",
                         {"anchor": anchor.id, "mode": "percent", "value": "-20"}, format="json")
        self.assertEqual(self.line(job, self.hardener).required_quantity, Decimal("400"))

    def test_scaling_guards(self):
        job = self.job_card()
        anchor = self.line(job, self.resin)
        url = f"/api/production/{job.id}/scale-materials/"
        for body in (
            {"anchor": anchor.id, "mode": "quantity", "value": "-10"},  # to zero
            {"anchor": anchor.id, "mode": "percent", "value": "-150"},
            {"anchor": anchor.id, "mode": "sideways", "value": "1"},
            {"anchor": 999999, "mode": "percent", "value": "5"},
            {"anchor": anchor.id, "mode": "percent", "value": "abc"},
        ):
            self.assertEqual(self.client.post(url, body, format="json").status_code, 400, body)
        # Cannot plan below what was already issued.
        self.add(self.resin_a, "10")
        self.add(self.hard_a, "1")
        self.client.post(f"/api/production/{job.id}/issue-materials/", {"lines": [
            {"job_card_material": anchor.id, "allocations": [{"warehouse": self.store.id, "material_source": self.resin_a.id, "quantity": "9"}]},
        ]}, format="json")
        res = self.client.post(url, {"anchor": anchor.id, "mode": "percent", "value": "-50"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("already issued", res.data["detail"])
        # Closed job cards cannot change.
        Production.objects.filter(pk=job.pk).update(status="PRODUCTION_COMPLETE")
        self.assertEqual(self.client.post(url, {"anchor": anchor.id, "mode": "percent", "value": "5"}, format="json").status_code, 400)


class IssueReturnTests(MaterialFixture):

    def test_fifo_suggestion_issue_and_return_move_real_stock(self):
        self.add(self.resin_b, "4")   # oldest lot
        self.add(self.resin_a, "20")
        self.add(self.hard_a, "2")
        job = self.job_card()
        resin = self.line(job, self.resin)
        suggestion = {row["material_name"]: row for row in self.client.get(f"/api/production/{job.id}/issue-suggestion/").json()}
        lots = suggestion["Resin"]["lots"]
        self.assertEqual([(lot["sm_code"], lot["suggested"]) for lot in lots], [("SM-M-R2", "4.0000"), ("SM-M-R1", "6.0000")])

        # The store person changes the split, then issues.
        res = self.client.post(f"/api/production/{job.id}/issue-materials/", {"lines": [
            {"job_card_material": resin.id, "allocations": [
                {"warehouse": self.store.id, "material_source": self.resin_a.id, "quantity": "7"},
                {"warehouse": self.store.id, "material_source": self.resin_b.id, "quantity": "3"},
            ]},
        ]}, format="json")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual((self.stock(self.resin_a), self.stock(self.resin_b)), (Decimal("13"), Decimal("1")))
        self.assertEqual(self.line(job, self.resin).issued_quantity, Decimal("10"))
        self.assertEqual(StockLedger.objects.filter(reference_type="JOB_CARD", movement_type="PRODUCTION_CONSUMPTION").count(), 2)

        # Over-issue refused; return goes back to its own lot only.
        over = self.client.post(f"/api/production/{job.id}/issue-materials/", {"lines": [
            {"job_card_material": resin.id, "allocations": [{"warehouse": self.store.id, "material_source": self.resin_a.id, "quantity": "1"}]},
        ]}, format="json")
        self.assertEqual(over.status_code, 400)
        wrong_lot = self.client.post(f"/api/production/{job.id}/return-materials/", {"lines": [
            {"job_card_material": resin.id, "warehouse": self.store.id, "material_source": self.resin_b.id, "quantity": "4"},
        ]}, format="json")
        self.assertEqual(wrong_lot.status_code, 400)
        ok = self.client.post(f"/api/production/{job.id}/return-materials/", {"lines": [
            {"job_card_material": resin.id, "warehouse": self.store.id, "material_source": self.resin_a.id, "quantity": "2"},
        ]}, format="json")
        self.assertEqual(ok.status_code, 200, ok.data)
        self.assertEqual(self.stock(self.resin_a), Decimal("15"))
        self.assertEqual(self.line(job, self.resin).issued_quantity, Decimal("8"))

    def test_issue_refused_beyond_store_stock_and_rolls_back(self):
        self.add(self.resin_a, "3")
        job = self.job_card()
        resin = self.line(job, self.resin)
        res = self.client.post(f"/api/production/{job.id}/issue-materials/", {"lines": [
            {"job_card_material": resin.id, "allocations": [
                {"warehouse": self.store.id, "material_source": self.resin_a.id, "quantity": "2"},
                {"warehouse": self.store.id, "material_source": self.resin_b.id, "quantity": "2"},  # none in stock
            ]},
        ]}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("Not enough stock", res.data["detail"])
        self.assertEqual(self.stock(self.resin_a), Decimal("3"))  # first allocation rolled back
        self.assertEqual(self.line(job, self.resin).issued_quantity, Decimal("0"))

    def test_wrong_material_source_refused(self):
        self.add(self.hard_a, "5")
        job = self.job_card()
        res = self.client.post(f"/api/production/{job.id}/issue-materials/", {"lines": [
            {"job_card_material": self.line(job, self.resin).id,
             "allocations": [{"warehouse": self.store.id, "material_source": self.hard_a.id, "quantity": "1"}]},
        ]}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("is not Resin", res.data["detail"])


class ShortageAlertTests(MaterialFixture):

    def shortage(self, job):
        return Alert.objects.filter(kind="MATERIAL_SHORTAGE", job_card_material=self.line(job, self.resin), status="OPEN").first()

    def test_new_job_card_beyond_stock_opens_shortage_and_inward_closes_it(self):
        self.add(self.resin_a, "4")
        self.add(self.hard_a, "5")
        job = self.job_card()
        from production.materials import evaluate_shortages
        evaluate_shortages(self.resin)  # what job card creation via the API does
        alert = self.shortage(job)
        self.assertIsNotNone(alert)
        self.assertIn("short of Resin by 6", alert.title)
        self.assertEqual(alert.link, f"/production/job-cards/{job.id}")
        self.add(self.resin_b, "3")  # inward, still short by 3
        alert.refresh_from_db()
        self.assertEqual(alert.status, "OPEN")
        self.assertIn("by 3", alert.title)
        self.add(self.resin_b, "3")  # inward covers it
        alert.refresh_from_db()
        self.assertEqual(alert.status, "RESOLVED")

    def test_oldest_job_card_is_served_first(self):
        self.add(self.resin_a, "15")
        first, second = self.job_card("JC-MAT-A"), self.job_card("JC-MAT-B")
        from production.materials import evaluate_shortages
        evaluate_shortages(self.resin)
        self.assertIsNone(self.shortage(first))
        self.assertIn("by 5", self.shortage(second).title)

    def test_issuing_everything_needs_no_alert_and_completion_closes_alert(self):
        self.add(self.resin_a, "10")
        self.add(self.hard_a, "1")
        job = self.job_card()
        resin = self.line(job, self.resin)
        self.client.post(f"/api/production/{job.id}/issue-materials/", {"lines": [
            {"job_card_material": resin.id, "allocations": [{"warehouse": self.store.id, "material_source": self.resin_a.id, "quantity": "10"}]},
        ]}, format="json")
        self.assertFalse(Alert.objects.filter(kind="MATERIAL_SHORTAGE", status="OPEN").exists())
        self.assertEqual(raw_material_stock(self.resin), Decimal("0"))
        # Scaling up creates a shortage; completing the job card closes it.
        self.client.post(f"/api/production/{job.id}/scale-materials/",
                         {"anchor": resin.id, "mode": "quantity", "value": "2"}, format="json")
        self.assertIsNotNone(self.shortage(job))
        job.status = "PRODUCTION_COMPLETE"
        job.save()
        self.assertIsNone(self.shortage(job))

    def test_low_stock_alert_includes_job_card_demand_and_suggested_order(self):
        self.add(self.resin_a, "4")
        job = self.job_card()
        from alerts.services import evaluate_low_stock
        alert = evaluate_low_stock(self.resin)  # 4 KG <= minimum? no: minimum 1
        self.assertIsNone(alert)
        self.client.post(f"/api/production/{job.id}/issue-materials/", {"lines": [
            {"job_card_material": self.line(job, self.resin).id,
             "allocations": [{"warehouse": self.store.id, "material_source": self.resin_a.id, "quantity": "4"}]},
        ]}, format="json")
        alert = Alert.objects.get(kind="LOW_STOCK", raw_material=self.resin, status="OPEN")
        # Needs 6 more for the job card + 1 minimum - 0 available = 7, but MOQ is 50.
        self.assertIn("open job cards still need 6 KG", alert.message)
        self.assertIn("Suggested order: 50 KG", alert.message)
        self.assertEqual(alert.data["job_card_demand"], "6.0000")
