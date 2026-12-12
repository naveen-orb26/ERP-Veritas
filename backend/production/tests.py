from decimal import Decimal
from unittest.mock import patch
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status

from users.models import User
from customers.models import Customer
from product_master.models import Product
from sampling.models import DevelopmentSample
from sales.models import SalesOrder, SalesOrderLine
from production.models import ProductionRequest, Production, ProductionBatch, BatchStage


class ProductionBatchStageConcurrencyAndWorkflowTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="production_operator@veritas.com",
            password="password123",
            role="admin",
            is_staff=True,
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user)

        self.customer = Customer.objects.create(
            customer_code="CUST-PROD-TEST",
            name="Production Test Customer",
        )
        self.sample = DevelopmentSample.objects.create(
            reference_code="SMP-BTN-01",
            product_name="Button Development Sample",
            mid_code="BTN",
        )
        self.product = Product.objects.create(
            sr_number="SR-PROD-TEST-01",
            product_name="Stage Test Button",
            development_sample=self.sample,
            default_units_per_packet=20,
            base_unit="GROSS",
        )
        self.order = SalesOrder.objects.create(
            order_number="SO-PROD-STAGE-01",
            customer=self.customer,
            order_date=timezone.now().date(),
            created_by=self.user,
        )
        self.line = SalesOrderLine.objects.create(
            sales_order=self.order,
            product=self.product,
            quantity=500,
            unit_price=Decimal("12.00"),
            line_total=Decimal("6000.00"),
        )
        self.pr = ProductionRequest.objects.create(
            source_type="SALES_ORDER",
            sales_order_line=self.line,
            product=self.product,
            requested_quantity=500,
        )
        self.jc = Production.objects.create(
            production_request=self.pr,
            product=self.product,
            planned_quantity=500,
            status="READY",
            created_by=self.user,
        )
        self.batch = ProductionBatch.objects.create(
            production=self.jc,
            batch_number="BATCH-PROD-STAGE-01",
            planned_quantity=500,
            status="PLANNED",
        )

    def test_start_valid_next_stage(self):
        """1. Starting a valid next stage transitions stage and batch to IN_PROGRESS."""
        url = f"/api/production-batches/{self.batch.id}/start-stage/"
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.batch.refresh_from_db()
        self.assertEqual(self.batch.status, "IN_PROGRESS")
        self.assertIsNotNone(self.batch.start_time)

        stage1 = self.batch.stages.get(sequence=1)
        self.assertEqual(stage1.status, "IN_PROGRESS")
        self.assertIsNotNone(stage1.started_at)

    def test_start_stage_while_another_is_in_progress_rejected(self):
        """2. Starting a stage while another is IN_PROGRESS is rejected."""
        url = f"/api/production-batches/{self.batch.id}/start-stage/"
        # Start first stage
        r1 = self.client.post(url)
        self.assertEqual(r1.status_code, status.HTTP_200_OK)

        # Attempt to start second stage while stage 1 is IN_PROGRESS
        r2 = self.client.post(url)
        self.assertEqual(r2.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("A stage is already in progress", r2.data["detail"])

    def test_complete_stage_and_advance_workflow_state(self):
        """3. Completing each stage advances workflow through Mixing -> Casting -> Turning -> Polishing."""
        start_url = f"/api/production-batches/{self.batch.id}/start-stage/"
        complete_url = f"/api/production-batches/{self.batch.id}/complete-stage/"

        # Execute all 4 sequential stages
        for seq in range(1, 5):
            r_start = self.client.post(start_url)
            self.assertEqual(r_start.status_code, status.HTTP_200_OK)
            stage = self.batch.stages.get(sequence=seq)
            self.assertEqual(stage.status, "IN_PROGRESS")

            r_comp = self.client.post(complete_url)
            self.assertEqual(r_comp.status_code, status.HTTP_200_OK)
            stage.refresh_from_db()
            self.assertEqual(stage.status, "COMPLETED")

        self.batch.refresh_from_db()
        self.assertEqual(self.batch.status, "PRODUCTION_COMPLETE")
        self.assertIsNotNone(self.batch.end_time)

    def test_duplicate_stage_completion_rejected(self):
        """4. Calling complete-stage when no stage is active is rejected."""
        complete_url = f"/api/production-batches/{self.batch.id}/complete-stage/"
        response = self.client.post(complete_url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("No active stage", response.data["detail"])

    def test_start_stage_after_batch_freeze_rejected(self):
        """5. Starting a stage on a frozen batch is rejected."""
        self.batch.is_frozen = True
        self.batch.frozen_reason = "Test freeze closure"
        self.batch.save(update_fields=["is_frozen", "frozen_reason"])

        url = f"/api/production-batches/{self.batch.id}/start-stage/"
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("is frozen due to production closure", response.data["detail"])

    def test_complete_stage_after_batch_freeze_rejected(self):
        """6. Completing a stage on a frozen batch is rejected."""
        url_start = f"/api/production-batches/{self.batch.id}/start-stage/"
        r_start = self.client.post(url_start)
        self.assertEqual(r_start.status_code, status.HTTP_200_OK)

        self.batch.is_frozen = True
        self.batch.frozen_reason = "Mid-production freeze"
        self.batch.save(update_fields=["is_frozen", "frozen_reason"])

        url_comp = f"/api/production-batches/{self.batch.id}/complete-stage/"
        response = self.client.post(url_comp)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("stage progress is blocked", response.data["detail"])

    def test_invalid_stage_order_prevented(self):
        """7. Sequential stage progression strictly prevents skipping or out-of-order execution."""
        start_url = f"/api/production-batches/{self.batch.id}/start-stage/"
        complete_url = f"/api/production-batches/{self.batch.id}/complete-stage/"

        # Start stage 1 (Mixing)
        self.client.post(start_url)
        stage1 = self.batch.stages.get(sequence=1)
        self.assertEqual(stage1.status, "IN_PROGRESS")
        self.assertEqual(stage1.stage_name, "Mixing")

        # Stage 2 (Casting) must still be PENDING
        stage2 = self.batch.stages.get(sequence=2)
        self.assertEqual(stage2.status, "PENDING")
        self.assertEqual(stage2.stage_name, "Casting")

        # Complete stage 1
        self.client.post(complete_url)

        # Now start next stage: it MUST be stage 2 (Casting)
        self.client.post(start_url)
        stage2.refresh_from_db()
        self.assertEqual(stage2.status, "IN_PROGRESS")

    def test_atomic_rollback_when_workflow_update_fails(self):
        """8. If workflow update fails during start_stage, transaction rolls back cleanly."""
        start_url = f"/api/production-batches/{self.batch.id}/start-stage/"
        stage1 = self.batch.stages.get(sequence=1)

        with patch("production.workflow.update_production_workflow", side_effect=RuntimeError("Workflow crash simulation")):
            with self.assertRaises(RuntimeError):
                self.client.post(start_url)

        # Stage 1 and Batch must have rolled back to initial state
        stage1.refresh_from_db()
        self.assertEqual(stage1.status, "PENDING")
        self.batch.refresh_from_db()
        self.assertEqual(self.batch.status, "PLANNED")
        self.assertIsNone(self.batch.start_time)
