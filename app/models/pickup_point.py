
"""Pickup points table for buyer collection locations."""

from datetime import datetime

from app.extensions import db


class PickupPoint(db.Model):
    __tablename__ = "pickup_points"

    id = db.Column(db.Integer, primary_key=True)

    # Full address returned by OpenStreetMap Nominatim
    address = db.Column(db.String(500), nullable=False)

    # Geographic coordinates for Leaflet map markers
    latitude = db.Column(db.Float, nullable=False)
    longitude = db.Column(db.Float, nullable=False)

    is_active = db.Column(
        db.Boolean,
        nullable=False,
        default=True,
        index=True
    )

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow
    )

    def __repr__(self):
        return f"<PickupPoint {self.address}>"
