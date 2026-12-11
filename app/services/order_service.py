"""Order creation, ownership checks and delivery tracking."""

from datetime import date, datetime
from decimal import Decimal

from app.extensions import db
from app.models.deal import Deal, DealParticipant
from app.models.order import Order
from app.models.product import Product
from app.services import delivery_service


def create_order_for_participant(participant, checkout=None):
    """Create one order for a paid participant.

    When a PendingCheckout is supplied, use its immutable delivery snapshot.
    The payment callback passes the checkout so a later change to the buyer's
    saved delivery option cannot alter the order being created.

    The caller controls the surrounding database transaction.
    """
    if participant is None:
        raise ValueError("A valid deal participant is required.")

    if participant.id is None:
        db.session.flush()

    existing_order = Order.query.filter_by(
        participant_id=participant.id
    ).first()
    if existing_order:
        return existing_order

    if checkout is not None:
        if (
            checkout.deal_id != participant.deal_id
            or checkout.buyer_id != participant.buyer_id
        ):
            raise ValueError("Checkout does not match this deal participant.")

        if Decimal(str(checkout.expected_amount)) != Decimal(
            str(participant.amount_paid)
        ):
            raise ValueError("Checkout amount does not match the participant payment.")

        delivery_selection_id = checkout.delivery_selection_id
        delivery_method = checkout.delivery_method
        delivery_region = checkout.delivery_region
        delivery_address = checkout.delivery_address
        delivery_charge = checkout.delivery_charge
    else:
        # Backwards-compatible path for local test scripts that create a
        # DealParticipant manually instead of going through checkout.
        selection = delivery_service.get_selection(participant.buyer_id)
        if selection is None:
            raise ValueError("Buyer has no saved delivery selection.")

        delivery_selection_id = selection.id
        delivery_method = selection.delivery_method
        delivery_region = selection.region
        delivery_address = selection.address
        delivery_charge = selection.delivery_charge

    if not delivery_method or not delivery_address or delivery_charge is None:
        raise ValueError("The checkout does not contain complete delivery details.")

    order = Order(
        participant_id=participant.id,
        delivery_selection_id=delivery_selection_id,
        delivery_method=delivery_method,
        delivery_region=delivery_region,
        delivery_address=delivery_address,
        delivery_charge=delivery_charge,
        status="Confirmed",
    )
    db.session.add(order)
    db.session.flush()
    return order


def get_buyer_orders(buyer_id):
    """Return only orders belonging to the specified buyer."""
    return (
        Order.query
        .join(DealParticipant, Order.participant_id == DealParticipant.id)
        .filter(DealParticipant.buyer_id == buyer_id)
        .order_by(Order.created_at.desc())
        .all()
    )


def get_seller_orders(seller_id):
    """Return only orders for products owned by the specified seller."""
    return (
        Order.query
        .join(DealParticipant, Order.participant_id == DealParticipant.id)
        .join(Deal, DealParticipant.deal_id == Deal.id)
        .join(Product, Deal.product_id == Product.id)
        .filter(Product.seller_id == seller_id)
        .order_by(Order.created_at.desc())
        .all()
    )


def get_buyer_order(order_id, buyer_id):
    """Return an order only when it belongs to the specified buyer."""
    return (
        Order.query
        .join(DealParticipant, Order.participant_id == DealParticipant.id)
        .filter(
            Order.id == order_id,
            DealParticipant.buyer_id == buyer_id,
        )
        .first()
    )


def get_seller_order(order_id, seller_id):
    """Return an order only when its product belongs to the specified seller."""
    return (
        Order.query
        .join(DealParticipant, Order.participant_id == DealParticipant.id)
        .join(Deal, DealParticipant.deal_id == Deal.id)
        .join(Product, Deal.product_id == Product.id)
        .filter(
            Order.id == order_id,
            Product.seller_id == seller_id,
        )
        .first()
    )


def get_next_status(current_status):
    """Return the only allowed next status in the order lifecycle."""
    try:
        current_index = Order.STATUSES.index(current_status)
    except ValueError:
        return None

    next_index = current_index + 1
    if next_index >= len(Order.STATUSES):
        return None

    return Order.STATUSES[next_index]


def set_expected_delivery_date(order, expected_date):
    """Save a seller-entered expected delivery date after validation."""
    if order.status == "Delivered":
        raise ValueError("Cannot change delivery date after delivery.")

    if not isinstance(expected_date, date) or isinstance(expected_date, datetime):
        raise ValueError("A valid delivery date is required.")

    if expected_date < date.today():
        raise ValueError("Delivery date cannot be in the past.")

    order.expected_delivery_date = expected_date
    db.session.commit()
    return order


def update_status(order, new_status):
    """Enforce Confirmed -> Packed -> Shipped -> Delivered."""
    expected_status = get_next_status(order.status)

    if expected_status is None:
        raise ValueError("This order has already reached its final status.")

    if new_status != expected_status:
        raise ValueError(
            f"Invalid status transition. Next status must be {expected_status}."
        )

    order.status = new_status
    db.session.commit()
    return order


def is_order_late(order, today=None):
    """An order is late only after its expected date has passed and it is not delivered."""
    if today is None:
        today = date.today()

    return (
        order.expected_delivery_date is not None
        and order.expected_delivery_date < today
        and order.status != "Delivered"
    )


def confirm_received(order):
    """Allow the buyer to confirm receipt only after seller marks Delivered."""
    if order.status != "Delivered":
        raise ValueError("You can confirm receipt only after delivery.")

    if order.buyer_confirmed_at is not None:
        raise ValueError("You have already confirmed this order.")

    order.buyer_confirmed_at = datetime.utcnow()
    db.session.commit()
    return order


def report_problem(order, message):
    """Save one buyer problem report and prevent repeat submissions."""
    message = (message or "").strip()

    if not message:
        raise ValueError("Please describe the problem.")

    if len(message) > 5000:
        raise ValueError("Problem report cannot exceed 5000 characters.")

    if order.buyer_confirmed_at is not None:
        raise ValueError("You have already confirmed receipt.")

    if order.problem_report:
        raise ValueError("A problem has already been reported.")

    order.problem_report = message
    order.problem_reported_at = datetime.utcnow()
    db.session.commit()
    return order
