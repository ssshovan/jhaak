
"""Seller ratings and reviews (Module 3 - SCRUM-42)."""

from datetime import datetime

from app.extensions import db


class SellerReview(db.Model):
    __tablename__ = "seller_reviews"

    id = db.Column(db.Integer, primary_key=True)

    order_id = db.Column(
        db.Integer,
        db.ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    buyer_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    seller_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False,
        index=True,
    )

    rating = db.Column(
        db.Integer,
        nullable=False,
    )

    review = db.Column(
        db.Text,
        nullable=False,
    )

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    order = db.relationship(
        "Order",
        backref=db.backref("seller_review", uselist=False),
    )

    buyer = db.relationship(
        "User",
        foreign_keys=[buyer_id],
    )

    seller = db.relationship(
        "User",
        foreign_keys=[seller_id],
    )

    __table_args__ = (
        db.CheckConstraint(
            "rating >= 1 AND rating <= 5",
            name="ck_seller_review_rating",
        ),
    )

    def __repr__(self):
        return (
            f"<SellerReview {self.id} "
            f"seller={self.seller_id} "
            f"rating={self.rating}>"
        )
