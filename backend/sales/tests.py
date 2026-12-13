from datetime import date

from django.test import TestCase

from customers.models import Customer
from sales.models import SalesOrder
from users.models import User


class OrderNumberTests(TestCase):

    def setUp(self):
        self.customer = Customer.objects.create(
            name="Numbering Co", customer_code="CUST-NUM", billing_address="X", shipping_address="X", state="Karnataka"
        )
        self.user = User.objects.create_user(email="numbering@example.com", password="pw-123456", role="manager")

    def order(self, day):
        return SalesOrder.objects.create(customer=self.customer, order_date=day, created_by=self.user)

    def test_numbers_never_repeat_after_a_delete_and_follow_the_order_year(self):
        first = self.order(date(2026, 3, 1))
        second = self.order(date(2026, 3, 2))
        self.assertEqual((first.order_number, second.order_number), ("SO-2026-00001", "SO-2026-00002"))
        first.delete()  # count()+1 would hand out SO-2026-00002 again
        self.assertEqual(self.order(date(2026, 3, 3)).order_number, "SO-2026-00003")
        self.assertEqual(self.order(date(2027, 1, 5)).order_number, "SO-2027-00001")
