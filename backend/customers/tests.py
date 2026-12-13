from django.test import TestCase
from rest_framework.test import APIClient

from users.models import User


class CustomerCreditDaysTests(TestCase):

    def test_credit_days_required_when_creating(self):
        manager = User.objects.create_user(email="m@cust.test", password="pw-123456", role="manager")
        client = APIClient()
        client.force_authenticate(user=manager)
        base = {"customer_code": "C-1", "name": "Credit Co", "billing_address": "X", "shipping_address": "X",
                "state": "Karnataka"}
        res = client.post("/api/customers/", base, format="json")
        self.assertEqual(res.status_code, 400)
        self.assertIn("credit_days", res.data)
        res = client.post("/api/customers/", {**base, "credit_days": 0}, format="json")  # advance
        self.assertEqual(res.status_code, 201, res.data)
