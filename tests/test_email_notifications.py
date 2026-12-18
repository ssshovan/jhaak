"""Unit tests for SCRUM-43. No real email or payment API calls."""
import unittest
from decimal import Decimal
from types import SimpleNamespace as NS
from unittest.mock import patch

import requests
from flask import Flask

from app.services import email_notifications as events
from app.services import email_service, email_templates


class EmailTests(unittest.TestCase):
    def setUp(self):
        self.app = Flask(__name__)
        self.app.config.update(
            BREVO_API_KEY="mock-key",
            BREVO_SENDER_EMAIL="sender@example.com",
            STRIPE_SECRET_KEY="sk_test_mock",
        )
        self.context = self.app.app_context()
        self.context.push()
        self.addCleanup(self.context.pop)
        self.buyer = NS(name="Buyer", email="buyer@example.com")
        self.seller = NS(name="Seller", email="seller@example.com")
        self.product = NS(name="Product")
        self.deal = NS(
            id=7, status="successful", joined_count=2,
            min_group_size=2, current_price=Decimal("80.00"),
            product=self.product,
        )
        self.participant = NS(id=1, buyer=self.buyer, amount_paid=Decimal("100.00"))
        self.deal.participants = [self.participant]
        self.order = NS(
            id=4, buyer=self.buyer, seller=self.seller, product=self.product,
            deal=self.deal, delivery_charge=Decimal("0.00"), status="Packed",
            delivery_method="Pickup", expected_delivery_date=None,
        )

    @patch.object(events, "send_branded_email")
    def test_payment_receipt_uses_buyer_and_actual_amount(self, send):
        tx = NS(reference_code="PAY-1", amount=Decimal("100.00"))
        events.send_payment_receipt(self.order, tx)
        kwargs = send.call_args.kwargs
        self.assertEqual(kwargs["recipient_email"], self.buyer.email)
        self.assertIn(("Total amount paid", "BDT 100.00"), kwargs["details"])
        self.assertIn("[TEST]", kwargs["subject"])

    @patch.object(events, "send_branded_email")
    def test_order_status_recipient_and_details(self, send):
        events.send_order_status_update(self.order)
        kwargs = send.call_args.kwargs
        self.assertEqual(kwargs["recipient_email"], self.buyer.email)
        self.assertIn(("Order status", "Packed"), kwargs["details"])

    @patch.object(events, "send_branded_email")
    def test_payout_uses_actual_release_amounts(self, send):
        release = dict(deal_id=7, gross_amount=80, commission_amount=4,
                       payout_amount=76, payout_ref="OUT-1")
        events.send_seller_payout_notice(self.order, release)
        kwargs = send.call_args.kwargs
        self.assertEqual(kwargs["recipient_email"], self.seller.email)
        self.assertIn(("Net seller payout", "BDT 76.00"), kwargs["details"])
        self.assertIn("does not confirm an external bank transfer", kwargs["message"])

    @patch.object(events, "send_branded_email")
    def test_successful_deal_refund_reference(self, send):
        events.send_deal_result(
            self.deal, self.participant,
            dict(state="gateway_recorded", amount=20, reference="re_test"),
        )
        kwargs = send.call_args.kwargs
        self.assertIn(("Final product price", "BDT 80.00"), kwargs["details"])
        self.assertIn(("Refund reference", "re_test"), kwargs["details"])

    @patch.object(events, "send_branded_email")
    def test_failed_refund_is_not_described_as_paid(self, send):
        self.deal.status = "failed"
        events.send_deal_result(
            self.deal, self.participant, dict(state="not_confirmed", amount=100)
        )
        kwargs = send.call_args.kwargs
        self.assertIn(("Refund status", "Not confirmed"), kwargs["details"])
        self.assertIn("has not been confirmed", kwargs["message"])

    @patch.object(events, "send_branded_email")
    def test_open_deal_has_no_result_email(self, send):
        self.deal.status = "open"
        self.assertEqual(events.send_deal_result(
            self.deal, self.participant, {}
        )[0], "skipped")
        send.assert_not_called()

    @patch.object(events, "send_branded_email")
    def test_deal_result_individual_recipients(self, send):
        buyer2 = NS(name="Buyer 2", email="buyer2@example.com")
        self.deal.participants.append(NS(id=2, buyer=buyer2, amount_paid=100))
        events.send_deal_results(
            self.deal, {1: dict(state="not_required"), 2: dict(state="not_required")}
        )
        self.assertEqual(send.call_count, 2)
        self.assertEqual(
            [call.kwargs["recipient_email"] for call in send.call_args_list],
            [self.buyer.email, buyer2.email],
        )

    @patch.object(email_service.requests, "post")
    def test_testing_mode_never_sends(self, post):
        self.app.config["TESTING"] = True
        self.assertEqual(email_service.send_email("r@example.com", "Title", "Text")[0], "skipped")
        post.assert_not_called()

    @patch.object(email_service.requests, "post")
    def test_missing_credentials_skip(self, post):
        self.app.config["BREVO_API_KEY"] = None
        self.assertEqual(email_service.send_email("r@example.com", "Title", "Text")[0], "skipped")
        post.assert_not_called()

    @patch.object(email_service.requests, "post")
    def test_accepted_response(self, post):
        post.return_value.status_code = 201
        self.assertEqual(email_service.send_email("r@example.com", "Title", "Text")[0], "sent")
        self.assertEqual(post.call_args.kwargs["json"]["to"], [{"email": "r@example.com"}])

    @patch.object(email_service.requests, "post")
    def test_provider_failure_is_safe(self, post):
        post.side_effect = requests.Timeout
        self.assertEqual(email_service.send_email("r@example.com", "Title", "Text")[0], "failed")

    @patch.object(email_templates, "send_email")
    def test_template_escapes_html(self, send):
        email_templates.send_branded_email(
            "r@example.com", "Subject", "<script>", "A & B",
            "Status", [("Item", "<img>")],
        )
        html = send.call_args.args[3]
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("&lt;img&gt;", html)
        self.assertNotIn("<script>", html)


if __name__ == "__main__":
    unittest.main()
