"""SSLCommerz sandbox session creation and payment validation."""

from decimal import Decimal
import uuid

import requests
from flask import current_app


def _base_url() -> str:
    if current_app.config.get("SSLCZ_IS_SANDBOX", True):
        return "https://sandbox.sslcommerz.com"
    return "https://securepay.sslcommerz.com"


def generate_gateway_tran_id(deal_id: int, buyer_id: int) -> str:
    return f"JHK-{deal_id}-{buyer_id}-{uuid.uuid4().hex[:10].upper()}"


def _gateway_address(address):
    # Only shorten the address sent to the payment gateway.
    address = " ".join((address or "").split())
    return address[:50].strip() or "Dhaka"


def initiate_deal_payment(
    *,
    tran_id: str,
    total_amount: Decimal,
    deal,
    buyer,
    selection,
    checkout_token: str,
    success_url: str,
    fail_url: str,
    cancel_url: str,
    ipn_url: str,
) -> str:
    """Create SSLCommerz session and return GatewayPageURL."""
    store_id = current_app.config.get("SSLCZ_STORE_ID")
    store_passwd = current_app.config.get("SSLCZ_STORE_PASSWD")

    if not store_id or not store_passwd:
        raise RuntimeError("SSLCommerz credentials are missing in .env.")

    # Sandbox uses a known-good test address for pickup orders.
    if current_app.config.get("SSLCZ_IS_SANDBOX", True) and selection.delivery_method == "pickup":
        gateway_address = "Dhaka"
    else:
        gateway_address = _gateway_address(selection.address)

    payload = {
        "store_id": store_id,
        "store_passwd": store_passwd,
        "total_amount": f"{Decimal(str(total_amount)):.2f}",
        "currency": "BDT",
        "tran_id": tran_id,
        "success_url": success_url,
        "fail_url": fail_url,
        "cancel_url": cancel_url,
        "ipn_url": ipn_url,
        "emi_option": 0,
        "cus_name": buyer.name,
        "cus_email": buyer.email,
        "cus_add1": gateway_address,
        "cus_city": "Dhaka",
        "cus_postcode": "1212",
        "cus_country": "Bangladesh",
        "cus_phone": buyer.phone or "01700000000",
        "shipping_method": (
            "YES" if selection.delivery_method == "home" else "NO"
        ),
        "num_of_item": 1,
        "ship_name": buyer.name,
        "ship_add1": gateway_address,
        "ship_city": "Dhaka",
        "ship_postcode": "1212",
        "ship_country": "Bangladesh",
        "product_name": deal.product.name[:100],
        "product_category": (
            deal.product.category.name if deal.product.category else "General"
        ),
        "product_profile": "general",
        "value_a": str(deal.id),
        "value_b": str(buyer.id),
        "value_c": f"{Decimal(str(total_amount)):.2f}",
        "value_d": checkout_token,
    }

    response = requests.post(
        f"{_base_url()}/gwprocess/v4/api.php",
        data=payload,
        timeout=30,
    )
    response.raise_for_status()

    try:
        data = response.json()
    except ValueError as exc:
        raise RuntimeError("SSLCommerz returned a non-JSON response.") from exc

    if not isinstance(data, dict):
        raise RuntimeError("SSLCommerz returned an unexpected response format.")

    if data.get("status") != "SUCCESS" or not data.get("GatewayPageURL"):
        current_app.logger.warning(
            "SSLCommerz session failed: HTTP %s, status=%r, response keys=%s",
            response.status_code,
            data.get("status"),
            list(data.keys()),
        )
        raise RuntimeError("SSLCommerz could not create the payment session.")

    return data["GatewayPageURL"]


def validate_payment(val_id: str) -> dict:
    """Validate a payment directly with SSLCommerz."""
    params = {
        "val_id": val_id,
        "store_id": current_app.config.get("SSLCZ_STORE_ID"),
        "store_passwd": current_app.config.get("SSLCZ_STORE_PASSWD"),
        "format": "json",
    }
    response = requests.get(
        f"{_base_url()}/validator/api/validationserverAPI.php",
        params=params,
        timeout=30,
    )
    response.raise_for_status()
    return response.json()
