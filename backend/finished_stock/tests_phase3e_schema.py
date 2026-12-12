from decimal import Decimal
from django.test import TestCase
from django.utils import timezone
from users.models import User
from customers.models import Customer
from product_master.models import Product
from sales.models import SalesOrder, SalesOrderLine
from packing.models import Packet, Inspection
from finished_stock.models import FinishedStockPacket, FinishedStockMovement, StockReworkOperation
from production.models import Production, ProductionRequest, ProductionBatch


class Phase3ESchemaTest(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="tester@example.com",
            password="password",
            role="admin",
            is_staff=True
        )
        self.customer = Customer.objects.create(
            customer_code="CUST-SCHEMA",
            name="Schema Test Customer"
        )
        self.product = Product.objects.create(
            sr_number="SR-SCHEMA-01",
            product_name="Button A",
            description="Button A Standard",
            default_units_per_packet=25
        )
        self.target_product = Product.objects.create(
            sr_number="SR-SCHEMA-02",
            product_name="Button A Dyed",
            description="Button A Dyed Target",
            default_units_per_packet=25
        )
        self.order = SalesOrder.objects.create(
            order_number="SO-SCHEMA-01",
            customer=self.customer,
            order_date=timezone.now().date(),
            status="CONFIRMED",
            created_by=self.user
        )
        self.order_line = SalesOrderLine.objects.create(
            sales_order=self.order,
            product=self.target_product,
            sr_number=self.target_product.sr_number,
            quantity=100,
            unit_price=Decimal("10.00"),
            line_total=Decimal("1000.00")
        )
        self.pr = ProductionRequest.objects.create(
            source_type="SALES_ORDER",
            sales_order_line=self.order_line,
            product=self.product,
            requested_quantity=100
        )
        self.job_card = Production.objects.create(
            production_request=self.pr,
            product=self.product,
            job_card_number="JC-SCHEMA-01",
            planned_quantity=100,
            created_by=self.user
        )
        self.batch = ProductionBatch.objects.create(
            production=self.job_card,
            batch_number="B-SCHEMA-01",
            planned_quantity=100
        )
        self.inspection = Inspection.objects.create(
            batch=self.batch,
            accepted_quantity=100,
            rejected_quantity=0,
            status="COMPLETED"
        )
        self.packet = Packet.objects.create(
            packet_number="PKT-SCHEMA-01",
            packet_sequence=1,
            inspection=self.inspection,
            units_in_packet=50,
            status="IN_STOCK",
            allocation_type="STOCK",
            reservation_status="UNRESERVED"
        )
        self.stock_entry = getattr(self.packet, "stock_entry", None)
        if not self.stock_entry:
            self.stock_entry = FinishedStockPacket.objects.create(
                packet=self.packet,
                status="IN_STOCK"
            )

    def test_stock_rework_operation_schema_and_relations(self):
        rework_op = StockReworkOperation.objects.create(
            rework_number="RWK-001",
            source_packet=self.packet,
            input_quantity=40,
            target_product=self.target_product,
            destination_sales_order_line=self.order_line,
            created_by=self.user
        )
        self.assertEqual(rework_op.destination_sales_order_line, self.order_line)
        self.assertIn(rework_op, self.order_line.rework_operations.all())
        self.assertEqual(rework_op.status, "INITIATED")

    def test_finished_stock_movement_types_and_fields(self):
        movement_types = [
            "SURPLUS_IN",
            "STOCK_OUT",
            "RETURN_IN",
            "RETURN_OUT",
            "ALLOCATED_TO_ORDER",
            "RELEASED_FROM_ALLOCATION",
            "SENT_TO_REWORK",
            "REWORK_CANCELLED",
            "REWORK_CONSUMED",
            "DISPATCHED",
        ]
        for m_type in movement_types:
            movement = FinishedStockMovement.objects.create(
                product=self.product,
                packet=self.packet,
                created_by=self.user,
                movement_type=m_type,
                quantity=10,
                remarks=f"Testing {m_type}"
            )
            self.assertEqual(movement.movement_type, m_type)
            self.assertEqual(movement.packet, self.packet)
            self.assertEqual(movement.created_by, self.user)

    def test_production_model_field_verification(self):
        # Explicit confirmation of user constraint #5:
        # Production model uses `planned_quantity` and links to SalesOrderLine through `production_request`
        self.assertTrue(hasattr(self.job_card, 'planned_quantity'))
        self.assertFalse(hasattr(self.job_card, 'total_quantity'))
        self.assertFalse(hasattr(self.job_card, 'sales_order_line'))
        self.assertEqual(self.job_card.production_request.sales_order_line, self.order_line)
