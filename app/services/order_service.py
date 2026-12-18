
"""Order creation, ownership checks, delivery tracking and conversations."""

from datetime import date, datetime
from decimal import Decimal

from app.extensions import db
from app.models import order
from app.models.deal import Deal, DealParticipant
from app.models.order import Order
from app.models.order_message import OrderMessage
from app.models.product import Product
from app.services import delivery_service
from app.services import escrow_service, email_notifications


def create_order_for_participant(participant, checkout=None):
    """Create one order for a paid participant.

    When a PendingCheckout is supplied, use its immutable delivery snapshot.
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
            raise ValueError(
                "Checkout amount does not match the participant payment."
            )

        delivery_selection_id = checkout.delivery_selection_id
        delivery_method = checkout.delivery_method
        delivery_region = checkout.delivery_region
        delivery_address = checkout.delivery_address
        delivery_charge = checkout.delivery_charge

    else:
        # Backwards-compatible path for local test scripts.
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

    email_notifications.safe_send(email_notifications.send_order_status_update, order)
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

    if order.deal.status != "successful":
        raise ValueError("Delivery confirmation requires a successful group deal.")

    release_info = escrow_service.release_order_escrow(order, commit=False)
    order.buyer_confirmed_at = datetime.utcnow()
    db.session.commit()

    email_notifications.safe_send(email_notifications.send_seller_payout_notice, order, release_info)
    return order, release_info


# ============================================================
# BUYER-SELLER ORDER CONVERSATION
# ============================================================

def _get_conversation_query(order):
    """Return messages belonging to an order in chronological order."""
    return (
        OrderMessage.query
        .filter_by(order_id=order.id)
        .order_by(OrderMessage.created_at.asc(), OrderMessage.id.asc())
    )


def _restore_legacy_problem_report(order):
    """Preserve an old one-time complaint as the first conversation message."""
    existing_message = _get_conversation_query(order).first()

    if existing_message or not order.problem_report:
        return False

    legacy_message = OrderMessage(
        order_id=order.id,
        sender_id=order.participant.buyer_id,
        message=order.problem_report,
        created_at=(
            order.problem_reported_at
            or order.created_at
            or datetime.utcnow()
        ),
    )

    db.session.add(legacy_message)
    db.session.flush()

    return True


def get_conversation_messages(order):
    """Get the complete buyer-seller conversation for an order.

    Old complaints are displayed even before they are converted
    into permanent OrderMessage records.
    """
    messages = _get_conversation_query(order).all()

    if messages:
        return messages

    if order.problem_report:
        legacy_message = OrderMessage(
            order_id=order.id,
            sender_id=order.participant.buyer_id,
            message=order.problem_report,
            created_at=(
                order.problem_reported_at
                or order.created_at
                or datetime.utcnow()
            ),
        )

        legacy_message.sender = order.buyer

        return [legacy_message]

    return []


def send_conversation_message(order, sender, message):
    """Send a message as the order's buyer or seller.

    Buyers can reopen a closed conversation.
    Sellers can reply only while the conversation is open.
    """
    message = (message or "").strip()

    if not message:
        raise ValueError("Please enter a message.")

    if len(message) > 5000:
        raise ValueError("Message cannot exceed 5000 characters.")

    buyer_id = order.participant.buyer_id
    seller_id = order.seller.id

    if sender.id == buyer_id:
        sender_role = "buyer"

    elif sender.id == seller_id:
        sender_role = "seller"

    else:
        raise ValueError("You are not allowed to access this conversation.")

    # Convert an older complaint into the first permanent message.
    _restore_legacy_problem_report(order)

    has_messages = _get_conversation_query(order).first() is not None

    # A buyer must initiate a new conversation.
    if sender_role == "seller" and not has_messages:
        raise ValueError("The buyer must report a problem first.")

    # Do not allow a new complaint after receipt confirmation.
    # Existing conversations can still be continued.
    if (
        sender_role == "buyer"
        and order.buyer_confirmed_at is not None
        and not has_messages
    ):
        raise ValueError("You have already confirmed receipt of this order.")

    # Sellers cannot reply after closing the conversation.
    if order.conversation_status == "closed":
        if sender_role == "seller":
            raise ValueError(
                "This conversation is closed. The buyer must reopen it first."
            )

        # A buyer can reopen an unresolved issue.
        order.conversation_status = "open"
        order.conversation_closed_at = None

    # Record the first complaint in the original fields for compatibility.
    if sender_role == "buyer" and not order.problem_report:
        order.problem_report = message
        order.problem_reported_at = datetime.utcnow()

    order.conversation_status = "open"

    conversation_message = OrderMessage(
        order_id=order.id,
        sender_id=sender.id,
        message=message,
    )

    db.session.add(conversation_message)
    db.session.commit()

    return conversation_message


def report_problem(order, message):
    """Backward-compatible complaint submission using the conversation system."""
    return send_conversation_message(order, order.buyer, message)


def close_conversation(order, seller):
    """Allow only the order's seller to close an active conversation."""
    if seller.id != order.seller.id:
        raise ValueError("Only this order's seller can close the conversation.")

    if order.conversation_status == "closed":
        raise ValueError("This conversation is already closed.")

    # Preserve any older complaint before closing.
    _restore_legacy_problem_report(order)

    if _get_conversation_query(order).first() is None:
        raise ValueError("There is no conversation to close.")

    order.conversation_status = "closed"
    order.conversation_closed_at = datetime.utcnow()

    db.session.commit()

    return order
