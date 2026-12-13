"""
P2-A role hierarchy: admin > board > manager > staff.

Checks the approved access matrix at the API boundary and that staff never
receive price fields.
"""

from datetime import date
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from core.permissions import ROLE_RANK, can_see_prices, has_role
from core.renderers import PRICE_FIELDS, strip_prices
from customers.models import Customer
from product_master.models import Product
from sales.models import SalesOrder, SalesOrderLine
from users.models import User


def _client(user):
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _keys(data):
    """All dict keys anywhere in a JSON-like structure."""
    found = set()
    if isinstance(data, dict):
        for key, value in data.items():
            found.add(key)
            found |= _keys(value)
    elif isinstance(data, list):
        for item in data:
            found |= _keys(item)
    return found


class RoleHierarchyTests(TestCase):

    @classmethod
    def setUpTestData(cls):
        cls.users = {
            role: User.objects.create_user(email=f"{role}@roles.test", password="pw-123456", role=role)
            for role in ("staff", "manager", "board", "admin")
        }
        cls.customer = Customer.objects.create(
            name="Role Garments",
            customer_code="CUST-ROLE",
            billing_address="Bengaluru",
            shipping_address="Bengaluru",
            state="Karnataka",
        )
        cls.product = Product.objects.create(
            sr_number="SR-ROLE-01",
            product_name="Role Button",
            category="BUTTON",
            size_or_variant="24L",
            color="Black",
            default_units_per_packet=50,
        )
        cls.order = SalesOrder.objects.create(
            order_number="SO-ROLE-001",
            customer=cls.customer,
            order_date=date.today(),
            created_by=cls.users["manager"],
            status="DRAFT",
        )
        cls.line = SalesOrderLine.objects.create(
            sales_order=cls.order,
            product=cls.product,
            sr_number=cls.product.sr_number,
            quantity=100,
            unit_price=Decimal("3.00"),
            line_total=Decimal("300.00"),
        )

    def client_for(self, role):
        return _client(self.users[role])

    # ---------------------------------------------------------------
    # hierarchy helpers
    # ---------------------------------------------------------------

    def test_rank_order_and_defaults(self):
        self.assertEqual(sorted(ROLE_RANK, key=ROLE_RANK.get), ["staff", "manager", "board", "admin"])
        self.assertEqual(User.objects.create_user(email="new@roles.test", password="x").role, "staff")
        self.assertTrue(has_role(self.users["admin"], "board"))
        self.assertFalse(has_role(self.users["manager"], "board"))
        self.assertFalse(can_see_prices(self.users["staff"]))
        self.assertTrue(can_see_prices(self.users["manager"]))

    # ---------------------------------------------------------------
    # analytics: board and admin only
    # ---------------------------------------------------------------

    def test_dashboard_is_board_and_admin_only(self):
        self.assertIn(APIClient().get("/api/dashboard/overview/").status_code, (401, 403))
        for role, expected in (("staff", 403), ("manager", 403), ("board", 200), ("admin", 200)):
            self.assertEqual(self.client_for(role).get("/api/dashboard/overview/").status_code, expected, role)

    # ---------------------------------------------------------------
    # sales: staff read without prices; manager+ decides
    # ---------------------------------------------------------------

    def test_staff_reads_orders_without_any_price_field(self):
        for path in (f"/api/sales-orders/{self.order.id}/", "/api/sales-orders/", f"/api/sales-order-lines/{self.line.id}/"):
            res = self.client_for("staff").get(path)
            self.assertEqual(res.status_code, 200, path)
            leaked = _keys(res.json()) & PRICE_FIELDS
            self.assertFalse(leaked, f"{path} leaked {leaked}")

    def test_manager_and_above_see_prices(self):
        for role in ("manager", "board", "admin"):
            res = self.client_for(role).get(f"/api/sales-orders/{self.order.id}/")
            self.assertEqual(res.status_code, 200)
            self.assertIn("unit_price", _keys(res.json()), role)

    def test_staff_cannot_create_or_confirm_orders(self):
        payload = {
            "customer": self.customer.id,
            "lines": [{"product": self.product.id, "quantity": 10, "unit_price": "1.00"}],
        }
        self.assertEqual(self.client_for("staff").post("/api/sales-orders/", payload, format="json").status_code, 403)
        self.assertEqual(self.client_for("staff").post(f"/api/sales-orders/{self.order.id}/confirm/").status_code, 403)
        self.assertEqual(self.client_for("manager").post(f"/api/sales-orders/{self.order.id}/confirm/").status_code, 200)

    def test_customer_decisions_are_manager_and_above(self):
        for action in ("resolve-surplus", "resolve-shortage"):
            res = self.client_for("staff").post(f"/api/sales-order-lines/{self.line.id}/{action}/", {}, format="json")
            self.assertEqual(res.status_code, 403, action)

    # ---------------------------------------------------------------
    # masters, production planning, purchasing
    # ---------------------------------------------------------------

    def test_staff_reads_masters_but_cannot_edit(self):
        staff = self.client_for("staff")
        self.assertEqual(staff.get("/api/customers/").status_code, 200)
        self.assertEqual(staff.get("/api/products/").status_code, 200)
        self.assertEqual(staff.patch(f"/api/customers/{self.customer.id}/", {"name": "X"}, format="json").status_code, 403)
        self.assertEqual(staff.patch(f"/api/products/{self.product.id}/", {"color": "Red"}, format="json").status_code, 403)
        self.assertEqual(
            self.client_for("manager").patch(f"/api/customers/{self.customer.id}/", {"name": "Role Garments Ltd"}, format="json").status_code,
            200,
        )

    def test_production_requests_are_planned_by_manager_and_above(self):
        payload = {"source_type": "MANUAL", "product": self.product.id, "requested_quantity": 50}
        self.assertEqual(self.client_for("staff").post("/api/production-requests/", payload, format="json").status_code, 403)
        self.assertEqual(self.client_for("staff").get("/api/production-batches/").status_code, 200)

    def test_purchase_and_grn_approval_are_manager_and_above(self):
        staff = self.client_for("staff")
        self.assertEqual(staff.get("/api/purchase-orders/").status_code, 200)
        self.assertEqual(staff.post("/api/purchase-orders/999999/approve/").status_code, 403)
        self.assertEqual(staff.post("/api/grns/999999/approve/").status_code, 403)
        # Manager passes the role check (then 404 for the missing record).
        self.assertEqual(self.client_for("manager").post("/api/purchase-orders/999999/approve/").status_code, 404)

    # ---------------------------------------------------------------
    # invoice drafts: manager and above
    # ---------------------------------------------------------------

    def test_invoice_drafts_are_manager_and_above(self):
        self.assertEqual(self.client_for("staff").get("/api/invoices/").status_code, 403)
        self.assertEqual(self.client_for("staff").post("/api/dispatch/999999/generate-invoice/").status_code, 403)
        for role in ("manager", "board", "admin"):
            self.assertEqual(self.client_for(role).get("/api/invoices/").status_code, 200, role)

    # ---------------------------------------------------------------
    # renderer
    # ---------------------------------------------------------------

    def test_strip_prices_is_exact_and_recursive(self):
        data = {
            "quantity": 5,
            "gst_percentage": "18.00",
            "total_quantity": 5,
            "unit_price": "1.00",
            "lines": [{"rate": "2.00", "line_total": "10.00", "dispatched_quantity": 5}],
        }
        self.assertEqual(
            strip_prices(data),
            {"quantity": 5, "gst_percentage": "18.00", "total_quantity": 5, "lines": [{"dispatched_quantity": 5}]},
        )


class GoodsReceiptRoleTests(TestCase):
    """Staff record receipts; cost comes from the PO and approval stays with managers."""

    @classmethod
    def setUpTestData(cls):
        from inventory.models import Warehouse
        from purchases.models import PurchaseOrder, PurchaseOrderLine
        from raw_materials.models import MaterialSource, RawMaterial
        from vendors.models import Vendor

        cls.staff = User.objects.create_user(email="grn.staff@roles.test", password="pw-123456", role="staff")
        vendor = Vendor.objects.create(vendor_code="V-ROLE", vendor_name="Role Resins", state="Karnataka")
        material = RawMaterial.objects.create(material_code="RM-ROLE", material_name="Polyester Resin", base_unit="KG")
        cls.source = MaterialSource.objects.create(sm_code="SM-ROLE", raw_material=material, vendor=vendor)
        cls.warehouse = Warehouse.objects.create(warehouse_name="Main", warehouse_code="WH-ROLE", warehouse_type="RAW_MATERIAL")
        cls.po = PurchaseOrder.objects.create(
            po_number="PO-ROLE-1", vendor=vendor, po_date=date.today(),
            billing_address="Bengaluru", shipping_address="Bengaluru", status="APPROVED",
        )
        PurchaseOrderLine.objects.create(
            purchase_order=cls.po, material_source=cls.source, warehouse=cls.warehouse,
            ordered_quantity=Decimal("100"), pending_quantity=Decimal("100"), unit="KG",
            unit_cost=Decimal("42.5000"),
        )

    def test_staff_grn_takes_cost_from_po_and_cannot_approve_by_edit(self):
        from grn.models import GRN

        staff = _client(self.staff)
        payload = {
            "purchase_order": self.po.id,
            "vendor": self.po.vendor_id,
            "invoice_number": "SUP-INV-1",
            "status": "COMPLETED",
            "lines": [{
                "warehouse": self.warehouse.id,
                "material_source": self.source.id,
                "received_quantity": "10",
                "received_unit": "KG",
                "unit_cost": None,
                "tax_percent": "0",
            }],
        }
        res = staff.post("/api/grns/", payload, format="json")
        self.assertEqual(res.status_code, 201, res.content)
        grn = GRN.objects.get()
        self.assertEqual(grn.status, "DRAFT")
        self.assertEqual(grn.lines.get().unit_cost, Decimal("42.5000"))
        self.assertFalse(_keys(res.json()) & PRICE_FIELDS)

        payload["lines"][0]["unit_cost"] = "1.00"
        res = staff.put(f"/api/grns/{grn.id}/", payload, format="json")
        self.assertEqual(res.status_code, 200, res.content)
        grn.refresh_from_db()
        self.assertEqual(grn.status, "DRAFT")
        self.assertEqual(grn.lines.get().unit_cost, Decimal("42.5000"))
        self.assertEqual(staff.post(f"/api/grns/{grn.id}/approve/").status_code, 403)
