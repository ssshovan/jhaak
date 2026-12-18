"""Transactional email events for Jhaak (SCRUM-43)."""

from decimal import Decimal

from flask import current_app

from app.services.email_templates import send_branded_email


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
