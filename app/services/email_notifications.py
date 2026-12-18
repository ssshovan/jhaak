"""Transactional email events for Jhaak (SCRUM-43)."""

from decimal import Decimal

from flask import current_app

from app.services.email_templates import send_branded_email
from app.services.email_service import is_configured


def money(amount):
    return f"BDT {Decimal(str(amount)):,.2f}"


def send_payment_receipt(order, transaction):
    """Notify a buyer after a validated payment is committed."""

    stripe_key = current_app.config.get("STRIPE_SECRET_KEY") or ""
    is_test = stripe_key.startswith(("sk_test_", "rk_test_"))

    details = [
        ("Order number", f"#{order.id}"),
        ("Deal number", f"#{order.deal.id}"),
        ("Product", order.product.name),
        ("Seller", order.seller.name),
        ("Payment reference", transaction.reference_code),
        ("Delivery charge", money(order.delivery_charge)),
        ("Total amount paid", money(transaction.amount)),
        ("Payment status", "Held in escrow"),
    ]

    subject = f"Jhaak - Payment Receipt #{order.id}"

    message = (
        f"Hi {order.buyer.name}! Your payment has been "
        "validated and your group deal order has been created. "
        "Your payment is held in escrow until the deal "
        "and delivery requirements are completed."
    )

    if is_test:
        subject = f"[TEST] {subject}"
        details.append(("Environment", "Stripe test mode"))
        message += " This is a test payment; no real funds were charged."

    return send_branded_email(
        recipient_email=order.buyer.email,
        subject=subject,
        title="Payment received!",
        message=message,
        status="Payment verified",
        details=details,
        tone="success",
    )


def safe_send(func, *args, **kwargs):
    """Do not let notification errors interrupt committed business events."""
    if not is_configured():
        return "skipped", "Brevo is disabled or not configured."
    try:
        return func(*args, **kwargs)
    except Exception:
        current_app.logger.warning(
            "Transactional email event failed: %s", func.__name__
        )
        return "failed", "Email event failed."


def send_deal_result(deal, participant, refund):
    """Send the actual deal result without promising unconfirmed refunds."""
    if deal.status not in ("successful", "failed"):
        return "skipped", "Deal has not closed."

    successful = deal.status == "successful"
    refund = refund or {"state": "not_confirmed"}
    state = refund.get("state")

    details = [
        ("Deal number", f"#{deal.id}"),
        ("Product", deal.product.name),
        ("Buyers joined", f"{deal.joined_count} / {deal.min_group_size} needed"),
        ("Original payment", money(participant.amount_paid)),
    ]
    if successful:
        details.append(("Final product price", money(deal.current_price)))

    if refund.get("amount") is not None:
        details.append(("Refund amount", money(refund["amount"])))

    refund_messages = {
        "not_required": (
            "Not required",
            "No tier-price refund is needed."
        ),
        "gateway_recorded": (
            "Gateway reference recorded",
            "A Stripe refund reference has been recorded. "
            "Check your transaction history; bank processing may take time."
        ),
        "ledger_only": (
            "Ledger recorded; gateway unconfirmed",
            "A refund was recorded in the ledger, but gateway "
            "confirmation is unavailable."
        ),
        "previously_recorded": (
            "Previously recorded",
            "The original payment was already marked refunded. "
            "Please check your transaction history."
        ),
        "not_confirmed": (
            "Not confirmed",
            "Your refund has not been confirmed. Check your "
            "transaction history or contact support."
        ),
    }
    refund_status, refund_message = refund_messages.get(
        state, refund_messages["not_confirmed"]
    )
    details.append(("Refund status", refund_status))

    if refund.get("reference"):
        details.append(("Refund reference", refund["reference"]))

    if successful:
        title = "Your group deal was successful!"
        message = (
            f"Hi {participant.buyer.name}! The minimum group size "
            f"was reached. Your final product price is "
            f"{money(deal.current_price)}. Delivery charges are separate. "
        )
        tone, status = "success", "Deal successful"
    else:
        title = "Your group deal has ended"
        message = (
            f"Hi {participant.buyer.name}! The deal did not reach "
            "its minimum group size. You are eligible for a full refund. "
        )
        tone, status = "danger", "Deal unsuccessful"

    return send_branded_email(
        recipient_email=participant.buyer.email,
        subject=f"Jhaak - {status} | Deal #{deal.id}",
        title=title,
        message=message + refund_message,
        status=status,
        details=details,
        tone=tone,
    )


def send_deal_results(deal, refund_outcomes):
    """Attempt every participating buyer independently."""
    return [
        safe_send(send_deal_result, deal, participant,
                  refund_outcomes.get(participant.id))
        for participant in deal.participants
    ]


def send_order_status_update(order):
    """Notify the buyer after a seller's valid status update."""
    messages = {
        "Packed": (
            "Your order is packed!",
            "The seller has packed your order."
        ),
        "Shipped": (
            "Your order has shipped!",
            "The seller has marked your order as shipped."
        ),
        "Delivered": (
            "Your order is marked delivered",
            "The seller has marked your order as delivered. "
            "Confirm receipt in Jhaak only if you have actually received it."
        ),
    }
    if order.status not in messages:
        return "skipped", "No status notification for this state."

    title, message = messages[order.status]
    details = [
        ("Order number", f"#{order.id}"),
        ("Product", order.product.name),
        ("Seller", order.seller.name),
        ("Delivery method", order.delivery_method),
        ("Order status", order.status),
    ]
    if order.expected_delivery_date:
        details.append(("Expected delivery", str(order.expected_delivery_date)))

    return send_branded_email(
        recipient_email=order.buyer.email,
        subject=f"Jhaak - Order #{order.id} | {order.status}",
        title=title,
        message=f"Hi {order.buyer.name}! {message}",
        status=order.status,
        details=details,
        tone="success" if order.status == "Delivered" else "info",
    )


def send_seller_payout_notice(order, release_info):
    """Notify the seller only after the escrow and payout rows commit."""
    details = [
        ("Order number", f"#{order.id}"),
        ("Deal number", f"#{release_info['deal_id']}"),
        ("Product", order.product.name),
        ("Gross amount", money(release_info["gross_amount"])),
        ("Platform commission (5%)", money(release_info["commission_amount"])),
        ("Net seller payout", money(release_info["payout_amount"])),
        ("Payout reference", release_info["payout_ref"]),
    ]
    message = (
        f"Hi {order.seller.name}! The buyer confirmed delivery. "
        "The escrow release and net payout have been recorded "
        "in your Jhaak seller earnings ledger. "
        "This notice does not confirm an external bank transfer."
    )
    stripe_key = current_app.config.get("STRIPE_SECRET_KEY") or ""
    if stripe_key.startswith(("sk_test_", "rk_test_")):
        details.append(("Environment", "Stripe test mode"))
        message += " No real funds were transferred in test mode."

    return send_branded_email(
        recipient_email=order.seller.email,
        subject=f"Jhaak - Seller Payout Recorded | Order #{order.id}",
        title="Your seller payout has been recorded",
        message=message,
        status="Escrow released",
        details=details,
        tone="success",
    )
