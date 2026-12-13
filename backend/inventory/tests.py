"""
Raw-material stock engine, goods receipt (GRN) stock inward and low-stock
alerts.
"""

from datetime import date
from decimal import Decimal
from io import StringIO

from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient

from alerts.models import Alert
from grn.models import GRN, GRNLine
from inventory.models import StockLedger, Warehouse
from inventory.stock import move_stock, raw_material_stock, stock_lots
from purchases.models import PurchaseOrder, PurchaseOrderLine
from raw_materials.models import MaterialSource, RawMaterial, RawMaterialInventory
from users.models import User
from vendors.models import Vendor


class StockFixture(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user(email="mgr@stock.test", password="pw-123456", role="manager")
        cls.staff = User.objects.create_user(email="staff@stock.test", password="pw-123456", role="staff")
        cls.vendor = Vendor.objects.create(vendor_code="V-STK", vendor_name="Stock Resins", state="Karnataka")
        cls.vendor2 = Vendor.objects.create(vendor_code="V-STK2", vendor_name="Other Resins", state="Karnataka")
        cls.resin = RawMaterial.objects.create(
            material_code="RM-RESIN", material_name="Resin", chemical_identity="Polyester", base_unit="KG",
            minimum_quantity=Decimal("20"), reorder_quantity=Decimal("50"),
        )
        cls.source = MaterialSource.objects.create(sm_code="SM-RESIN-1", raw_material=cls.resin, vendor=cls.vendor)
        cls.source2 = MaterialSource.objects.create(sm_code="SM-RESIN-2", raw_material=cls.resin, vendor=cls.vendor2)
        cls.store = Warehouse.objects.create(warehouse_name="Store", warehouse_code="WH-STK", warehouse_type="RAW_MATERIAL")
        cls.fg = Warehouse.objects.create(warehouse_name="FG", warehouse_code="WH-FG", warehouse_type="FINISHED_GOOD")

    def client_for(self, user):
        client = APIClient()
        client.force_authenticate(user=user)
        return client

    def stock(self, source=None):
        row = RawMaterialInventory.objects.filter(warehouse=self.store, material_source=source or self.source).first()
        return row.current_quantity if row else Decimal("0")


class StockEngineTests(StockFixture):

    def test_inward_and_issue_update_store_and_ledger_together(self):
        move_stock(warehouse=self.store, material_source=self.source, movement_type="OPENING",
                   quantity="100", user=self.manager, remarks="count")
        move_stock(warehouse=self.store, material_source=self.source, movement_type="PRODUCTION_CONSUMPTION",
                   quantity="30", user=self.manager)
        self.assertEqual(self.stock(), Decimal("70"))
        self.assertEqual(list(StockLedger.objects.order_by("id").values_list("direction", "quantity")),
                         [("IN", Decimal("100")), ("OUT", Decimal("30"))])
        self.assertEqual(StockLedger.objects.first().created_by, self.manager)

    def test_cannot_issue_more_than_available_and_nothing_changes(self):
        move_stock(warehouse=self.store, material_source=self.source, movement_type="OPENING", quantity="10", user=None)
        with self.assertRaisesMessage(ValidationError, "Not enough stock"):
            move_stock(warehouse=self.store, material_source=self.source, movement_type="MANUAL_ISSUE",
                       quantity="10.5", user=None)
        self.assertEqual(self.stock(), Decimal("10"))
        self.assertEqual(StockLedger.objects.count(), 1)

    def test_bad_inputs_refused(self):
        for kwargs, text in (
            ({"quantity": "0"}, "greater than zero"),
            ({"quantity": "-3"}, "greater than zero"),
            ({"movement_type": "TELEPORT"}, "Unknown stock movement"),
            ({"warehouse": "fg"}, "not a raw material store"),
        ):
            params = dict(warehouse=self.store, material_source=self.source, movement_type="OPENING",
                          quantity="5", user=None)
            params.update(kwargs)
            if params["warehouse"] == "fg":
                params["warehouse"] = self.fg
            with self.assertRaisesMessage(ValidationError, text):
                move_stock(**params)
        self.assertEqual(StockLedger.objects.count(), 0)

    def test_totals_and_fifo_lots_across_vendors(self):
        move_stock(warehouse=self.store, material_source=self.source2, movement_type="OPENING", quantity="5", user=None)
        move_stock(warehouse=self.store, material_source=self.source, movement_type="OPENING", quantity="8", user=None)
        self.assertEqual(raw_material_stock(self.resin), Decimal("13"))
        self.assertEqual([row.material_source for row in stock_lots(self.resin)], [self.source2, self.source])

    def test_ledger_is_read_only_and_adjust_is_manager_only_with_reason(self):
        staff, manager = self.client_for(self.staff), self.client_for(self.manager)
        body = {"warehouse": self.store.id, "material_source": self.source.id, "movement_type": "OPENING",
                "quantity": "40", "remarks": "Opening count"}
        self.assertEqual(manager.post("/api/stock-ledger/", body, format="json").status_code, 405)
        self.assertEqual(staff.post("/api/stock-ledger/adjust/", body, format="json").status_code, 403)
        self.assertEqual(manager.post("/api/stock-ledger/adjust/", {**body, "remarks": " "}, format="json").status_code, 400)
        res = manager.post("/api/stock-ledger/adjust/", body, format="json")
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(self.stock(), Decimal("40"))
        entry_id = StockLedger.objects.get().id
        self.assertEqual(manager.delete(f"/api/stock-ledger/{entry_id}/").status_code, 405)
        res = manager.post("/api/stock-ledger/adjust/", {**body, "movement_type": "ADJUSTMENT_OUT", "quantity": "41"}, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("Not enough stock", res.data["detail"])

    def test_integrity_command(self):
        move_stock(warehouse=self.store, material_source=self.source, movement_type="OPENING", quantity="9", user=None)
        out = StringIO()
        call_command("check_stock_integrity", stdout=out)
        self.assertIn("All stock rows match", out.getvalue())
        RawMaterialInventory.objects.update(current_quantity=Decimal("99"))
        out = StringIO()
        call_command("check_stock_integrity", stdout=out)
        self.assertIn("do not match", out.getvalue())


class LowStockAlertTests(StockFixture):

    def open_alert(self):
        return Alert.objects.filter(kind="LOW_STOCK", raw_material=self.resin, status="OPEN").first()

    def test_alert_opens_at_or_below_minimum_and_stays_single(self):
        move_stock(warehouse=self.store, material_source=self.source, movement_type="OPENING", quantity="25", user=None)
        self.assertIsNone(self.open_alert())
        move_stock(warehouse=self.store, material_source=self.source, movement_type="MANUAL_ISSUE", quantity="5", user=None)
        alert = self.open_alert()  # 20 == minimum
        self.assertIsNotNone(alert)
        self.assertEqual(alert.severity, "WARNING")
        self.assertIn("MOQ 50 KG", alert.message)
        move_stock(warehouse=self.store, material_source=self.source, movement_type="MANUAL_ISSUE", quantity="20", user=None)
        alert.refresh_from_db()
        self.assertEqual(alert.severity, "CRITICAL")
        self.assertIn("out of stock", alert.title)
        self.assertEqual(Alert.objects.filter(kind="LOW_STOCK").count(), 1)
        self.assertGreaterEqual(alert.events.count(), 2)

    def test_only_an_inward_above_minimum_resolves(self):
        move_stock(warehouse=self.store, material_source=self.source, movement_type="OPENING", quantity="10", user=None)
        self.assertIsNotNone(self.open_alert())
        move_stock(warehouse=self.store, material_source=self.source, movement_type="ADJUSTMENT_IN", quantity="5",
                   user=None, remarks="found")
        self.assertIsNotNone(self.open_alert())  # 15: inward but still below
        move_stock(warehouse=self.store, material_source=self.source2, movement_type="PURCHASE_IN", quantity="30", user=None)
        self.assertIsNone(self.open_alert())  # 45 across both vendors
        resolved = Alert.objects.get(kind="LOW_STOCK")
        self.assertEqual(resolved.status, "RESOLVED")
        self.assertIn("above the minimum", resolved.resolution)
        # Falling again opens a fresh alert; history stays.
        move_stock(warehouse=self.store, material_source=self.source2, movement_type="MANUAL_ISSUE", quantity="30", user=None)
        self.assertEqual(Alert.objects.filter(kind="LOW_STOCK").count(), 2)

    def test_master_changes_reevaluate(self):
        manager = self.client_for(self.manager)
        move_stock(warehouse=self.store, material_source=self.source, movement_type="OPENING", quantity="30", user=None)
        self.assertIsNone(self.open_alert())
        manager.patch(f"/api/raw-materials/{self.resin.id}/", {"minimum_quantity": "40"}, format="json")
        self.assertIsNotNone(self.open_alert())
        manager.patch(f"/api/raw-materials/{self.resin.id}/", {"minimum_quantity": "10"}, format="json")
        self.assertIsNone(self.open_alert())

    def test_alert_api_for_every_role_and_refresh_command(self):
        RawMaterialInventory.objects.all().delete()
        call_command("refresh_alerts", stdout=StringIO())
        self.assertIsNotNone(self.open_alert())  # no stock at all
        res = self.client_for(self.staff).get("/api/alerts/summary/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["open"], 1)
        self.assertEqual(res.data["critical"], 1)
        listing = self.client_for(self.staff).get("/api/alerts/?status=OPEN").json()
        self.assertEqual(listing["results"][0]["link"], f"/raw-materials/{self.resin.id}")
        self.assertEqual(self.client_for(self.staff).post("/api/alerts/", {}, format="json").status_code, 405)


class GoodsReceiptStockTests(StockFixture):

    def setUp(self):
        self.po = PurchaseOrder.objects.create(
            po_number="PO-STK-1", vendor=self.vendor, po_date=date.today(),
            billing_address="B", shipping_address="S", status="APPROVED",
        )
        self.po_line = PurchaseOrderLine.objects.create(
            purchase_order=self.po, material_source=self.source, warehouse=self.store,
            ordered_quantity=Decimal("100"), pending_quantity=Decimal("100"), unit="KG", unit_cost=Decimal("40"),
        )

    def make_grn(self, quantity="60", unit="KG"):
        res = self.client_for(self.manager).post("/api/grns/", {
            "purchase_order": self.po.id, "vendor": self.vendor.id, "invoice_number": "SUP-1",
            "lines": [{"warehouse": self.store.id, "material_source": self.source.id,
                       "received_quantity": quantity, "received_unit": unit, "unit_cost": "40", "tax_percent": "0"}],
        }, format="json")
        self.assertEqual(res.status_code, 201, res.content)
        return GRN.objects.get(pk=res.data["id"])

    def test_approve_adds_stock_updates_po_and_resolves_alert(self):
        move_stock(warehouse=self.store, material_source=self.source, movement_type="OPENING", quantity="5", user=None)
        self.assertTrue(Alert.objects.filter(kind="LOW_STOCK", status="OPEN").exists())
        grn = self.make_grn("60")
        self.assertEqual(self.stock(), Decimal("5"))  # draft does not touch stock
        res = self.client_for(self.manager).post(f"/api/grns/{grn.id}/approve/")
        self.assertEqual(res.status_code, 200, res.data)
        grn.refresh_from_db()
        self.po.refresh_from_db()
        self.po_line.refresh_from_db()
        self.assertEqual(grn.status, "APPROVED")
        self.assertEqual(self.stock(), Decimal("65"))
        self.assertEqual((self.po_line.received_quantity, self.po_line.pending_quantity), (Decimal("60"), Decimal("40")))
        self.assertEqual(self.po.status, "PARTIALLY_RECEIVED")
        entry = StockLedger.objects.get(movement_type="PURCHASE_IN")
        self.assertEqual((entry.reference_type, entry.reference_id, entry.created_by), ("GRN", grn.id, self.manager))
        self.assertFalse(Alert.objects.filter(kind="LOW_STOCK", status="OPEN").exists())
        # Approving twice is refused.
        self.assertEqual(self.client_for(self.manager).post(f"/api/grns/{grn.id}/approve/").status_code, 400)
        self.assertEqual(self.stock(), Decimal("65"))

    def test_units_convert_to_stock_unit(self):
        grn = self.make_grn("2500", "GRAM")
        res = self.client_for(self.manager).post(f"/api/grns/{grn.id}/approve/")
        self.assertEqual(res.status_code, 200, res.data)
        self.assertEqual(self.stock(), Decimal("2.5"))
        self.po_line.refresh_from_db()
        self.assertEqual(self.po_line.received_quantity, Decimal("2.5"))

    def test_cannot_exceed_pending_at_approval(self):
        first, second = self.make_grn("70"), self.make_grn("40")
        self.assertEqual(self.client_for(self.manager).post(f"/api/grns/{first.id}/approve/").status_code, 200)
        res = self.client_for(self.manager).post(f"/api/grns/{second.id}/approve/")
        self.assertEqual(res.status_code, 400)
        self.assertIn("pending", res.data["detail"])
        self.assertEqual(self.stock(), Decimal("70"))

    def test_cancel_reverses_stock_and_po_but_not_if_stock_used(self):
        grn = self.make_grn("100")
        manager = self.client_for(self.manager)
        manager.post(f"/api/grns/{grn.id}/approve/")
        self.po.refresh_from_db()
        self.assertEqual(self.po.status, "RECEIVED")

        move_stock(warehouse=self.store, material_source=self.source, movement_type="PRODUCTION_CONSUMPTION",
                   quantity="10", user=None)
        res = manager.post(f"/api/grns/{grn.id}/cancel/")
        self.assertEqual(res.status_code, 400)
        self.assertIn("Not enough stock", res.data["detail"])
        grn.refresh_from_db()
        self.assertEqual(grn.status, "APPROVED")

        move_stock(warehouse=self.store, material_source=self.source, movement_type="PRODUCTION_RETURN",
                   quantity="10", user=None)
        self.assertEqual(manager.post(f"/api/grns/{grn.id}/cancel/").status_code, 200)
        self.po.refresh_from_db()
        self.po_line.refresh_from_db()
        self.assertEqual(self.stock(), Decimal("0"))
        self.assertEqual((self.po.status, self.po_line.pending_quantity), ("APPROVED", Decimal("100")))

    def test_edge_cases_refused_before_saving(self):
        manager = self.client_for(self.manager)
        base = {"purchase_order": self.po.id, "vendor": self.vendor.id, "invoice_number": "X",
                "lines": [{"warehouse": self.store.id, "material_source": self.source.id,
                           "received_quantity": "1", "received_unit": "KG", "unit_cost": "40", "tax_percent": "0"}]}
        cases = [
            {**base, "vendor": self.vendor2.id},
            {**base, "lines": [{**base["lines"][0], "warehouse": self.fg.id}]},
            {**base, "lines": [{**base["lines"][0], "received_unit": "LITRE"}]},  # no KG-per-litre
            {**base, "lines": []},
        ]
        for body in cases:
            self.assertEqual(manager.post("/api/grns/", body, format="json").status_code, 400, body)
        self.po.status = "DRAFT"
        self.po.save()
        self.assertEqual(manager.post("/api/grns/", base, format="json").status_code, 400)
        self.assertEqual(GRN.objects.count(), 0)

    def test_approved_grn_cannot_be_edited_or_deleted_and_status_not_writable(self):
        manager = self.client_for(self.manager)
        grn = self.make_grn("10")
        res = manager.patch(f"/api/grns/{grn.id}/", {"status": "APPROVED"}, format="json")
        grn.refresh_from_db()
        self.assertEqual(grn.status, "DRAFT")
        self.assertEqual(self.stock(), Decimal("0"))
        manager.post(f"/api/grns/{grn.id}/approve/")
        self.assertEqual(manager.patch(f"/api/grns/{grn.id}/", {"remarks": "x"}, format="json").status_code, 400)
        self.assertEqual(manager.delete(f"/api/grns/{grn.id}/").status_code, 400)
        self.assertTrue(GRNLine.objects.filter(grn=grn).exists())
