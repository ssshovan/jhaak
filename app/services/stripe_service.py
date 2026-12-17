
"""Stripe Checkout session creation and payment verification (Test Mode)."""

from decimal import Decimal

import stripe
from flask import current_app


def _configure_stripe() -> None:
    """Load the Stripe secret key from Flask configuration."""
    secret_key = current_app.config.get("STRIPE_SECRET_KEY")

    if not secret_key:
        raise RuntimeError("STRIPE_SECRET_KEY is missing in .env.")

    stripe.api_key = secret_key


def create_deal_checkout_session(
    *,
    deal,
    buyer,
    selection,
    total_amount: Decimal,
    checkout_token: str,
    success_url: str,
    cancel_url: str,
):
    """Create a Stripe-hosted Checkout Session."""

    _configure_stripe()

    # Convert BDT to paisa (minor currency unit).
    unit_amount_paisa = int(
        (Decimal(str(total_amount)) * 100).to_integral_value()
    )

    delivery_label = (
        "Pickup Point"
        if selection.delivery_method == "pickup"
        else f"Home Delivery ({selection.region.title()} Dhaka)"
    )

    session = stripe.checkout.Session.create(
        mode="payment",
        customer_email=buyer.email,
        line_items=[
            {
                "price_data": {
                    "currency": "bdt",
                    "unit_amount": unit_amount_paisa,
                    "product_data": {
                        "name": f"{deal.product.name} (Deal #{deal.id})",
                        "description": f"Starting tier price + {delivery_label}",
                    },
                },
                "quantity": 1,
            }
        ],
        metadata={
            "deal_id": str(deal.id),
            "buyer_id": str(buyer.id),
            "expected_amount": f"{Decimal(str(total_amount)):.2f}",
            "checkout_token": checkout_token,
        },
        success_url=success_url,
        cancel_url=cancel_url,
    )

    return session


def retrieve_session(session_id: str):
    """Retrieve a Checkout Session to verify payment status."""

    _configure_stripe()

    return stripe.checkout.Session.retrieve(session_id)


def refund_payment(
    gateway_tran_id: str,
    amount_bdt: Decimal | None = None
):
    """
    Issue a full or partial Stripe refund.

    Accepts a PaymentIntent ID or Checkout Session ID.
    """

    _configure_stripe()

    if not gateway_tran_id:
        raise ValueError("Missing Stripe transaction ID for refund.")

    if gateway_tran_id.startswith("cs_"):
        session = stripe.checkout.Session.retrieve(gateway_tran_id)
        payment_intent_id = session.payment_intent
    else:
        payment_intent_id = gateway_tran_id

    if not payment_intent_id:
        raise RuntimeError(
            f"Could not resolve a PaymentIntent from '{gateway_tran_id}'."
        )

    params = {"payment_intent": payment_intent_id}

    if amount_bdt is not None:
        paisa = int(
            (Decimal(str(amount_bdt)) * 100).to_integral_value()
        )

        if paisa <= 0:
            raise ValueError("Refund amount must be greater than zero.")

        params["amount"] = paisa

    return stripe.Refund.create(**params)
