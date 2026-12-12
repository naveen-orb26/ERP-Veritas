from decimal import Decimal
from django.test import TestCase
from django.utils import timezone
from django.core.exceptions import ValidationError
from rest_framework.exceptions import ValidationError as DRFValidationError
from users.models import User
from customers.models import Customer
from product_master.models import Product
from sales.models import SalesOrder, SalesOrderLine
from production.models import Production, ProductionRequest, ProductionBatch
from packing.models import Inspection, ScrapLog
from packing.serializers import InspectionCreateSerializer
from packing.services import resolve_inspection_rejection


class Phase3EStep2InspectionCompatibilityTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="step2_qc@veritas.com",
            password="password123",
            role="admin",
            is_staff=True
        )
        self.customer = Customer.objects.create(
            customer_code="CUST-P3E-S2",
            name="Step 2 Customer"
        )
        self.product = Product.objects.create(
            sr_number="SR-P3E-S2-01",
            product_name="Step 2 Base Button",
            description="Testing rework inspection compatibility",
            default_units_per_packet=10
        )
        self.order = SalesOrder.objects.create(
            order_number="SO-P3E-S2-01",
            customer=self.customer,
            order_date=timezone.now().date(),
            status="CONFIRMED",
            created_by=self.user
        )
        self.line = SalesOrderLine.objects.create(
            sales_order=self.order,
            product=self.product,
            sr_number=self.product.sr_number,
            quantity=100,
            unit_price=Decimal("15.00"),
            line_total=Decimal("1500.00")
        )

    def _create_batch(self, planned_qty, is_rework=False, actual_qty=None, is_frozen=False):
        pr = ProductionRequest.objects.create(
            source_type="REWORK" if is_rework else "SALES_ORDER",
            sales_order_line=self.line,
            product=self.product,
            requested_quantity=planned_qty
        )
        jc = Production.objects.create(
            production_request=pr,
            product=self.product,
            planned_quantity=planned_qty,
            status="IN_PROGRESS",
            is_rework=is_rework,
            created_by=self.user
        )
        batch = ProductionBatch.objects.create(
            production=jc,
            batch_number=f"BATCH-{'RWK' if is_rework else 'STD'}-{ProductionBatch.objects.count() + 1}",
            planned_quantity=planned_qty,
            actual_quantity=actual_qty,
            status="PRODUCTION_COMPLETE",
            is_frozen=is_frozen
        )
        return batch

    def test_standard_production_exact_planned_quantity_passes(self):
        """1. Standard production still accepts exact planned-quantity inspection."""
        batch = self._create_batch(planned_qty=100, is_rework=False)
        data = {
            "batch": batch.id,
            "accepted_quantity": 90,
            "rejected_quantity": 10
        }
        serializer = InspectionCreateSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        insp = serializer.save()
        self.assertEqual(insp.accepted_quantity, 90)
        self.assertEqual(insp.rejected_quantity, 10)
        self.assertEqual(insp.total_inspected, 100)
        self.assertFalse(insp.is_reinspection)

    def test_standard_production_accepted_plus_rejected_less_than_planned_yield_shortfall_passes(self):
        """2. Standard production allows accepted + rejected < planned quantity (yield shortfall)."""
        batch = self._create_batch(planned_qty=100, is_rework=False)
        # 90 + 5 = 95 < 100
        data = {
            "batch": batch.id,
            "accepted_quantity": 90,
            "rejected_quantity": 5
        }
        serializer = InspectionCreateSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        insp = serializer.save()
        self.assertEqual(insp.accepted_quantity, 90)
        self.assertEqual(insp.rejected_quantity, 5)
        self.assertEqual(insp.total_inspected, 95)
        self.assertEqual(insp.shortage_quantity, 10)

    def test_standard_production_accepted_plus_rejected_greater_than_planned_surplus_passes(self):
        """2b. Standard production allows accepted + rejected > planned quantity (commercial surplus)."""
        batch = self._create_batch(planned_qty=100, is_rework=False)
        # 110 + 5 = 115 > 100
        data = {
            "batch": batch.id,
            "accepted_quantity": 110,
            "rejected_quantity": 5
        }
        serializer = InspectionCreateSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        insp = serializer.save()
        self.assertEqual(insp.accepted_quantity, 110)
        self.assertEqual(insp.rejected_quantity, 5)
        self.assertEqual(insp.total_inspected, 115)
        self.assertEqual(insp.shortage_quantity, 0)

    def test_negative_accepted_or_rejected_quantity_rejected(self):
        """2c. Negative accepted or rejected quantities are rejected."""
        batch = self._create_batch(planned_qty=100, is_rework=False)
        data_neg_acc = {
            "batch": batch.id,
            "accepted_quantity": -10,
            "rejected_quantity": 5
        }
        serializer1 = InspectionCreateSerializer(data=data_neg_acc)
        self.assertFalse(serializer1.is_valid())
        self.assertTrue("greater than or equal to 0" in str(serializer1.errors) or "cannot be negative" in str(serializer1.errors))

        data_neg_rej = {
            "batch": batch.id,
            "accepted_quantity": 90,
            "rejected_quantity": -5
        }
        serializer2 = InspectionCreateSerializer(data=data_neg_rej)
        self.assertFalse(serializer2.is_valid())
        self.assertTrue("greater than or equal to 0" in str(serializer2.errors) or "cannot be negative" in str(serializer2.errors))

    def test_standard_production_phase3d_scenario2_serializer_and_reconciliation(self):
        """2d. Phase 3D Scenario 2 behaviour (planned 1000, accepted 850, rejected 0) through serializer."""
        from sales.services import evaluate_sales_order_line_reconciliation
        from production.models import ProductionRequest, Production

        # Dedicated line with 1000 target to replicate Phase 3D Scenario 2 exactly
        so = SalesOrder.objects.create(
            order_number=f"SO-S2-TEST-{timezone.now().timestamp()}",
            customer=self.customer,
            order_date=timezone.now().date(),
            created_by=self.user,
        )
        line = SalesOrderLine.objects.create(
            sales_order=so,
            product=self.product,
            quantity=1000,
            agreed_fulfilment_quantity=1000,
            unit_price=Decimal("15.00"),
            line_total=Decimal("15000.00"),
        )
        pr = ProductionRequest.objects.create(
            source_type="SALES_ORDER",
            sales_order_line=line,
            product=self.product,
            requested_quantity=1000,
        )
        jc = Production.objects.create(
            production_request=pr,
            product=self.product,
            planned_quantity=1000,
            status="IN_PROGRESS",
            created_by=self.user,
        )
        batch = ProductionBatch.objects.create(
            production=jc,
            batch_number=f"BATCH-STD-S2-{timezone.now().timestamp()}",
            planned_quantity=1000,
            status="PRODUCTION_COMPLETE",
        )

        data = {
            "batch": batch.id,
            "accepted_quantity": 850,
            "rejected_quantity": 0,
        }
        serializer = InspectionCreateSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        insp = serializer.save()

        line.refresh_from_db()
        evaluate_sales_order_line_reconciliation(line)
        line.refresh_from_db()

        self.assertEqual(line.cumulative_accepted_quantity, 850)
        self.assertEqual(line.cumulative_rejected_quantity, 0)
        self.assertFalse(line.has_pending_production)
        self.assertEqual(line.commercial_shortage_quantity, 150)
        self.assertEqual(line.outstanding_unproduced_quantity, 150)
        self.assertEqual(line.fulfilment_status, "SHORTAGE_PENDING_APPROVAL")

    def test_raw_post_packets_returns_405(self):
        """PacketViewSet raw POST /api/packets/ returns HTTP 405 Method Not Allowed."""
        from rest_framework.test import APIClient
        client = APIClient()
        client.force_authenticate(user=self.user)
        response = client.post("/api/packets/", data={"some": "data"}, format="json")
        self.assertEqual(response.status_code, 405)

    def test_rework_input_40_actual_35_accepted_30_rejected_5_passes(self):
        """3. Rework input 40, actual quantity 35, accepted 30, rejected 5 passes."""
        batch = self._create_batch(planned_qty=40, is_rework=True, actual_qty=35)
        data = {
            "batch": batch.id,
            "accepted_quantity": 30,
            "rejected_quantity": 5
        }
        serializer = InspectionCreateSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        insp = serializer.save()
        self.assertEqual(insp.accepted_quantity, 30)
        self.assertEqual(insp.rejected_quantity, 5)
        self.assertEqual(insp.total_inspected, 35)
        self.assertEqual(batch.planned_quantity, 40, "planned_quantity must remain 40 (not overwritten)")
        self.assertEqual(batch.actual_quantity, 35)
        self.assertTrue(insp.is_reinspection)

    def test_rework_inspection_actual_quantity_none_rejected(self):
        """4. Rework inspection with actual_quantity=None is rejected."""
        batch = self._create_batch(planned_qty=40, is_rework=True, actual_qty=None)
        # Serializer validation
        data = {
            "batch": batch.id,
            "accepted_quantity": 35,
            "rejected_quantity": 0
        }
        serializer = InspectionCreateSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("Process-loss accounting must be completed", str(serializer.errors))

        # Model clean validation
        insp = Inspection(
            batch=batch,
            accepted_quantity=35,
            rejected_quantity=0
        )
        with self.assertRaises(ValidationError) as ctx:
            insp.clean()
        self.assertIn("Process-loss accounting must be completed", str(ctx.exception))

    def test_rework_inspection_actual_quantity_greater_than_planned_rejected(self):
        """5. Rework inspection with actual_quantity greater than planned_quantity is rejected."""
        batch = self._create_batch(planned_qty=40, is_rework=True, actual_qty=45)
        # Serializer validation
        data = {
            "batch": batch.id,
            "accepted_quantity": 40,
            "rejected_quantity": 5
        }
        serializer = InspectionCreateSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("Must be between 0 and planned quantity", str(serializer.errors))

        # Model clean validation
        insp = Inspection(
            batch=batch,
            accepted_quantity=40,
            rejected_quantity=5
        )
        with self.assertRaises(ValidationError) as ctx:
            insp.clean()
        self.assertIn("Must be between 0 and planned quantity", str(ctx.exception))

    def test_rework_inspection_accepted_plus_rejected_not_equal_actual_rejected(self):
        """6. Rework inspection with accepted + rejected not equal to actual_quantity is rejected."""
        batch = self._create_batch(planned_qty=40, is_rework=True, actual_qty=35)
        # 30 + 0 = 30 != 35
        data = {
            "batch": batch.id,
            "accepted_quantity": 30,
            "rejected_quantity": 0
        }
        serializer = InspectionCreateSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("must equal Batch Actual Quantity", str(serializer.errors))

        # Model clean validation
        insp = Inspection(
            batch=batch,
            accepted_quantity=30,
            rejected_quantity=0
        )
        with self.assertRaises(ValidationError) as ctx:
            insp.clean()
        self.assertIn("must equal batch actual quantity", str(ctx.exception))

    def test_existing_phase3b_scrap_only_rejection_resolution_remains_unchanged(self):
        """7. Existing Phase 3B SCRAP-only rejection resolution remains unchanged."""
        batch = self._create_batch(planned_qty=40, is_rework=True, actual_qty=35)
        insp = Inspection.objects.create(
            batch=batch,
            accepted_quantity=30,
            rejected_quantity=5,
            status="COMPLETED"
        )
        self.assertEqual(insp.remaining_rejected_quantity, 5)
        self.assertEqual(insp.rejected_resolution, "PENDING_DECISION")

        # Resolve rejection as SCRAP
        res = resolve_inspection_rejection(
            inspection_id=insp.id,
            action="SCRAP",
            quantity=5,
            reason="Color streak defect after dyeing rework",
            user=self.user
        )
        insp.refresh_from_db()
        self.assertEqual(res.action, "SCRAP")
        self.assertEqual(insp.remaining_rejected_quantity, 0)
        self.assertEqual(insp.rejected_resolution, "SCRAPPED")
        self.assertIsNotNone(res.scrap_log)

    def test_existing_phase3d_production_freeze_behavior_remains_unchanged(self):
        """8. Existing Phase 3D production freeze behavior remains unchanged."""
        frozen_batch = self._create_batch(planned_qty=40, is_rework=True, actual_qty=35, is_frozen=True)
        # Inspection creation on frozen batch must be rejected
        insp = Inspection(
            batch=frozen_batch,
            accepted_quantity=30,
            rejected_quantity=5
        )
        with self.assertRaises(ValidationError) as ctx:
            insp.clean()
        self.assertIn("Cannot record inspection for frozen batch", str(ctx.exception))
