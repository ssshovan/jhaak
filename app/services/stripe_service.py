"""Stripe Checkout session creation and payment verification (Test Mode)."""
from decimal import Decimal
import stripe
from flask import current_app


def _configure_stripe() -> None:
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
    success_url: str,
    cancel_url: str,
):
    """Create a Stripe-hosted Checkout Session and return the session object."""
    _configure_stripe()

    # Stripe expects amounts in the currency's minor unit (paisa for BDT)
    unit_amount_paisa = int((Decimal(str(total_amount)) * 100).to_integral_value())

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
        },
        success_url=success_url,
        cancel_url=cancel_url,
    )
    return session


def retrieve_session(session_id: str):
    """Retrieve a Checkout Session directly from Stripe to verify payment status."""
    _configure_stripe()
    return stripe.checkout.Session.retrieve(session_id)