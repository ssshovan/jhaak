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


def initiate_deal_payment(
    *,
    tran_id: str,
    total_amount: Decimal,
    deal,
    buyer,
    selection,
    success_url: str,
    fail_url: str,
    cancel_url: str,
    ipn_url: str,
) -> str:
    """Create an SSLCommerz payment session and return the GatewayPageURL."""
    store_id = current_app.config.get("SSLCZ_STORE_ID")
    store_passwd = current_app.config.get("SSLCZ_STORE_PASSWD")
    if not store_id or not store_passwd:
        raise RuntimeError("SSLCommerz sandbox credentials are missing in .env.")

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
        # Customer info
        "cus_name": buyer.name,
        "cus_email": buyer.email,
        "cus_add1": selection.address or "Dhaka",
        "cus_city": "Dhaka",
        "cus_postcode": "1212",
        "cus_country": "Bangladesh",
        "cus_phone": buyer.phone or "01700000000",
        # Shipping info
        "shipping_method": "YES" if selection.delivery_method == "home" else "NO",
        "num_of_item": 1,
        "ship_name": buyer.name,
        "ship_add1": selection.address or "Dhaka",
        "ship_city": "Dhaka",
        "ship_postcode": "1212",
        "ship_country": "Bangladesh",
        # Product info
        "product_name": deal.product.name[:100],
        "product_category": deal.product.category or "General",
        "product_profile": "general",
        # Pass-through metadata returned in callback
        "value_a": str(deal.id),
        "value_b": str(buyer.id),
        "value_c": f"{Decimal(str(total_amount)):.2f}",
    }

    resp = requests.post(
        f"{_base_url()}/gwprocess/v4/api.php",
        data=payload,
        timeout=20,
    )
    resp.raise_for_status()
    data = resp.json()

    if data.get("status") != "SUCCESS" or not data.get("GatewayPageURL"):
        reason = data.get("failedreason", "Unknown gateway error")
        raise RuntimeError(f"SSLCommerz session failed: {reason}")

    return data["GatewayPageURL"]


def validate_payment(val_id: str) -> dict:
    """Verify a completed transaction directly with SSLCommerz's Validation API."""
    params = {
        "val_id": val_id,
        "store_id": current_app.config.get("SSLCZ_STORE_ID"),
        "store_passwd": current_app.config.get("SSLCZ_STORE_PASSWD"),
        "format": "json",
    }
    resp = requests.get(
        f"{_base_url()}/validator/api/validationserverAPI.php",
        params=params,
        timeout=20,
    )
    resp.raise_for_status()
    return resp.json()