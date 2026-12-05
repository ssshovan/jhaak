"""Delivery selection and server-side charge calculation."""

import os
from decimal import Decimal

from app.extensions import db
from app.models.delivery import DeliverySelection
from app.models.pickup_point import PickupPoint


def get_rates():
    return {
        "pickup": Decimal(
            os.getenv("DELIVERY_PICKUP_CHARGE", "0")
        ),
        "inside": Decimal(
            os.getenv("DELIVERY_INSIDE_DHAKA_CHARGE", "60")
        ),
        "outside": Decimal(
            os.getenv("DELIVERY_OUTSIDE_DHAKA_CHARGE", "120")
        )
    }


def get_active_points():
    return PickupPoint.query.filter_by(
        is_active=True
    ).order_by(PickupPoint.address.asc()).all()


def get_selection(buyer_id):
    return DeliverySelection.query.filter_by(
        buyer_id=buyer_id
    ).first()


def save_selection(buyer_id, form):

    rates = get_rates()
    method = form.delivery_method.data

    pickup_point_id = None
    region = None

    if method == "pickup":

        point = db.session.get(
            PickupPoint,
            form.pickup_point_id.data
        ) if form.pickup_point_id.data else None

        if point is None or not point.is_active:
            raise ValueError(
                "Please select an available pickup point."
            )

        pickup_point_id = point.id
        address = point.address
        charge = rates["pickup"]

    elif method == "home":

        region = form.region.data
        address = (form.address.data or "").strip()

        if region not in ("inside", "outside"):
            raise ValueError(
                "Please select a valid delivery region."
            )

        if not address:
            raise ValueError(
                "Please enter your delivery address."
            )

        charge = rates[region]

    else:
        raise ValueError("Invalid delivery method.")

    selection = get_selection(buyer_id)

    if selection is None:
        selection = DeliverySelection(
            buyer_id=buyer_id
        )
        db.session.add(selection)

    selection.delivery_method = method
    selection.region = region
    selection.pickup_point_id = pickup_point_id
    selection.address = address
    selection.delivery_charge = charge

    db.session.commit()

    return selection