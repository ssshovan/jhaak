
"""Temporary checkout records preserving delivery details during payment."""

from datetime import datetime

from app.extensions import db


class PendingCheckout(db.Model):
    __tablename__ = "pending_checkouts"

    STATUSES = ("pending", "completed", "failed", "cancelled")

    id = db.Column(db.Integer, primary_key=True)

    # Secure reference passed through the SSLCommerz callback.
    token = db.Column(
        db.String(64),
        nullable=False,
        unique=True,
        index=True
    )

    gateway_tran_id = db.Column(
        db.String(100),
        nullable=False,
        unique=True,
        index=True
    )

    deal_id = db.Column(
        db.Integer,
        db.ForeignKey("deals.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    buyer_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    delivery_selection_id = db.Column(
        db.Integer,
        db.ForeignKey("delivery_selections.id", ondelete="SET NULL"),
        nullable=True
    )

    pickup_point_id = db.Column(
        db.Integer,
        db.ForeignKey("pickup_points.id", ondelete="SET NULL"),
        nullable=True
    )

    # Immutable delivery snapshot for this payment attempt.
    delivery_method = db.Column(db.String(20), nullable=False)
    delivery_region = db.Column(db.String(20), nullable=True)
    delivery_address = db.Column(db.String(500), nullable=False)
    delivery_charge = db.Column(db.Numeric(10, 2), nullable=False)

    expected_amount = db.Column(
        db.Numeric(10, 2),
        nullable=False
    )

    status = db.Column(
        db.String(20),
        nullable=False,
        default="pending",
        index=True
    )

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow
    )

    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow
    )

    def __repr__(self):
        return (
            f"<PendingCheckout {self.gateway_tran_id} "
            f"status={self.status}>"
        )
