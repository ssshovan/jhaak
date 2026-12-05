"""Saved delivery selection for each buyer."""

from datetime import datetime

from app.extensions import db


class DeliverySelection(db.Model):
    __tablename__ = "delivery_selections"

    id = db.Column(db.Integer, primary_key=True)

    buyer_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True
    )

    delivery_method = db.Column(
        db.String(20),
        nullable=False
    )

    region = db.Column(db.String(20))

    pickup_point_id = db.Column(
        db.Integer,
        db.ForeignKey("pickup_points.id", ondelete="SET NULL"),
        nullable=True
    )

    address = db.Column(db.String(500), nullable=False)

    delivery_charge = db.Column(
        db.Numeric(10, 2),
        nullable=False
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

    buyer = db.relationship("User")
    pickup_point = db.relationship("PickupPoint")