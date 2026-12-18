
"""Automated seller review tests - SCRUM-42."""

import unittest
from datetime import datetime, timedelta

from app import create_app
from app.extensions import db
from app.models.user import User
from app.models.product import Category, Product
from app.models.deal import Deal, DealParticipant, DealTier
from app.models.order import Order
from app.models.seller_review import SellerReview
from app.services import review_service
from config import Config


class TestConfig(Config):

    TESTING = True
    SECRET_KEY = "review-testing-only"

    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_ENGINE_OPTIONS = {}

    WTF_CSRF_ENABLED = False

    STRIPE_SECRET_KEY = None
    TELEGRAM_BOT_TOKEN = None
    GEMINI_API_KEY = None


class SellerReviewTests(unittest.TestCase):

    def setUp(self):

        self.app = create_app(TestConfig)

        self.context = self.app.app_context()
        self.context.push()

        assert db.engine.dialect.name == "sqlite"
        assert db.engine.url.database == ":memory:"

        db.create_all()

        self.client = self.app.test_client()

        self.buyer1 = User(
            name="Test Buyer One",
            email="one@example.com",
            role="buyer",
            password_hash="test-only",
        )

        self.buyer2 = User(
            name="Test Buyer Two",
            email="two@example.com",
            role="buyer",
            password_hash="test-only",
        )

        self.seller = User(
            name="Test Seller",
            email="seller@example.com",
            role="seller",
            password_hash="test-only",
        )

        category = Category(
            name="Test Category",
            slug="test-category",
        )

        db.session.add_all([
            self.buyer1,
            self.buyer2,
            self.seller,
            category,
        ])

        db.session.flush()

        product = Product(
            name="Test Product",
            seller_id=self.seller.id,
            category_id=category.id,
            price=100,
            stock=10,
            status="active",
        )

        db.session.add(product)
        db.session.flush()

        self.deal = Deal(
            product_id=product.id,
            min_group_size=2,
            deadline=datetime.utcnow() - timedelta(days=1),
            status="successful",
        )

        db.session.add(self.deal)
        db.session.flush()

        db.session.add(
            DealTier(
                deal_id=self.deal.id,
                min_buyers=1,
                price=100,
            )
        )

        self.order1 = self.make_order(self.buyer1)
        self.order2 = self.make_order(self.buyer2)

        db.session.commit()

    def tearDown(self):

        db.session.remove()
        db.drop_all()
        self.context.pop()

    def make_order(self, buyer):

        participant = DealParticipant(
            deal_id=self.deal.id,
            buyer_id=buyer.id,
            amount_paid=100,
        )

        db.session.add(participant)
        db.session.flush()

        order = Order(
            participant_id=participant.id,
            delivery_method="pickup",
            delivery_address="Test pickup point",
            delivery_charge=0,
            status="Delivered",
            buyer_confirmed_at=datetime.utcnow(),
        )

        db.session.add(order)
        db.session.flush()

        return order

    def login_as(self, user):

        from flask import g

        # Clear the previous cached login identity.
        g.pop("_login_user", None)

        with self.client.session_transaction() as session:

            session.clear()
            session["_user_id"] = str(user.id)
            session["_fresh"] = True

    def submit(self, order, rating=5, review="Great service"):

        return self.client.post(
            f"/buyer/orders/{order.id}/review",
            data={
                "rating": rating,
                "review": review,
            },
        )

    def test_valid_review(self):

        self.login_as(self.buyer1)

        response = self.submit(self.order1)

        self.assertEqual(response.status_code, 302)

        review = SellerReview.query.one()

        self.assertEqual(review.rating, 5)
        self.assertEqual(review.buyer_id, self.buyer1.id)
        self.assertEqual(review.seller_id, self.seller.id)
        self.assertEqual(review.order_id, self.order1.id)

    def test_duplicate_review_rejected(self):

        self.login_as(self.buyer1)

        self.submit(self.order1, 5)
        self.submit(self.order1, 1)

        self.assertEqual(SellerReview.query.count(), 1)
        self.assertEqual(SellerReview.query.one().rating, 5)

    def test_other_buyers_order_rejected(self):

        self.login_as(self.buyer2)

        response = self.submit(self.order1)

        self.assertEqual(response.status_code, 404)
        self.assertEqual(SellerReview.query.count(), 0)

    def test_seller_cannot_submit_review(self):

        self.login_as(self.seller)

        response = self.submit(self.order1)

        self.assertEqual(response.status_code, 403)
        self.assertEqual(SellerReview.query.count(), 0)

    def test_anonymous_user_rejected(self):

        response = self.submit(self.order1)

        self.assertEqual(response.status_code, 302)
        self.assertEqual(SellerReview.query.count(), 0)

    def test_failed_deal_rejected(self):

        self.deal.status = "failed"
        db.session.commit()

        self.login_as(self.buyer1)

        self.submit(self.order1)

        self.assertEqual(SellerReview.query.count(), 0)

    def test_unconfirmed_receipt_rejected(self):

        self.order1.buyer_confirmed_at = None
        db.session.commit()

        self.login_as(self.buyer1)

        self.submit(self.order1)

        self.assertEqual(SellerReview.query.count(), 0)

    def test_invalid_rating_rejected(self):

        self.login_as(self.buyer1)

        for rating in ["0", "6", "abc", "3.5", ""]:

            with self.subTest(rating=rating):

                self.submit(self.order1, rating)

                self.assertEqual(
                    SellerReview.query.count(),
                    0,
                )

    def test_invalid_review_rejected(self):

        self.login_as(self.buyer1)

        for review in ["", "   ", "x" * 2001]:

            with self.subTest(review=review):

                self.submit(
                    self.order1,
                    5,
                    review,
                )

                self.assertEqual(
                    SellerReview.query.count(),
                    0,
                )

    def test_average_rating_calculation(self):

        self.login_as(self.buyer1)
        self.submit(self.order1, 5)

        self.login_as(self.buyer2)
        self.submit(self.order2, 3)

        summary = review_service.get_seller_review_overview(
            self.seller.id
        )

        self.assertEqual(summary["average_rating"], 4.0)
        self.assertEqual(summary["review_count"], 2)
        self.assertEqual(summary["rating_counts"][5], 1)
        self.assertEqual(summary["rating_counts"][3], 1)

    def test_missing_csrf_token_rejected(self):

        self.login_as(self.buyer1)

        self.app.config["WTF_CSRF_ENABLED"] = True

        response = self.submit(self.order1)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(SellerReview.query.count(), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
