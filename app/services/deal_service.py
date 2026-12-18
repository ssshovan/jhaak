"""
Group deal rules (Module 2 – Shovan).

A deal has a minimum group size, a deadline and up to MAX_TIERS price tiers:
  tier 1 = starting price, from the first buyer (what a buyer pays when joining)
  tier 2 / tier 3 = optional, unlocked when more buyers join; each must be cheaper.
"""
from datetime import timedelta

from app.extensions import db
from app.models.deal import Deal, DealTier
from app.models.product import Product
from app.utils.timezone import bd_to_utc, utc_now

from decimal import Decimal
import uuid

from app.models.transaction import EscrowStatus, Transaction, TransactionType
from app.services import stripe_service
from app.services import notification_service, stripe_service, email_notifications

MAX_TIERS = 3
MIN_GROUP_SIZE = 2
MIN_DEADLINE_HOURS = 1        # deadline must be at least 1 hour away
MAX_DEADLINE_DAYS = 30        # ... and at most 30 days away


def open_deal_for(product):
    """The product's current open (not yet ended) deal, or None."""
    return product.open_deal


# ---------- buyer side: browsing deals ----------

# key in the URL -> (label in the Sort dropdown, function used to sort the list)
DEAL_SORTS = {
    "ending_soon": ("Ending soon", lambda d: d.deadline),
    "almost_there": ("Almost there", lambda d: (d.buyers_to_minimum, d.deadline)),
    "biggest_saving": ("Biggest saving", lambda d: -(d.product.price - d.current_price)),
    "newest": ("Newest", lambda d: -d.created_at.timestamp()),
}


def open_deals(sort="ending_soon", limit=None):
    """All deals buyers can join now (live product, open, before the deadline), sorted."""
    deals = (Deal.query.join(Deal.product)
             .filter(Deal.status == "open", Deal.deadline > utc_now(), Product.status == "active")
             .all())
    key = DEAL_SORTS.get(sort, DEAL_SORTS["ending_soon"])[1]
    deals.sort(key=key)
    return deals[:limit] if limit else deals


def has_joined(deal, user):
    """True if this user already joined the deal."""
    if not user.is_authenticated:
        return False
    return any(p.buyer_id == user.id for p in deal.participants)


def eligible_products(seller):
    """Products this seller can start a deal for: live, at least 2 in stock, no open deal."""
    products = (seller.products
                .filter(Product.status == "active", Product.stock >= MIN_GROUP_SIZE)
                .order_by(Product.name)
                .all())
    return [p for p in products if open_deal_for(p) is None]


def read_tiers(form):
    """[(min_buyers, price), ...] from the form; tier 1 always starts at 1 buyer."""
    tiers = [(1, form.tier1_price.data)]
    for n in range(2, MAX_TIERS + 1):
        buyers = getattr(form, f"tier{n}_buyers").data
        price = getattr(form, f"tier{n}_price").data
        if buyers is not None or price is not None:
            tiers.append((buyers, price))
    return tiers


def check_deal(product, form):
    """
    All business rules for a new deal.
    Returns {field_name: error message}; an empty dict means the deal is valid.
    """
    errors = {}

    # --- product ---
    if product.status != "active":
        errors["product_id"] = "Publish this product before starting a deal."
    elif open_deal_for(product):
        errors["product_id"] = "This product already has an open deal."

    # --- minimum group size: between 2 and the stock (each buyer gets 1 unit) ---
    size = form.min_group_size.data
    if size is not None and size > product.stock:
        errors["min_group_size"] = f"You only have {product.stock} in stock, so at most {product.stock} buyers can join."

    # --- deadline: between 1 hour and 30 days from now ---
    if form.deadline.data:
        deadline_utc = bd_to_utc(form.deadline.data)
        if deadline_utc < utc_now() + timedelta(hours=MIN_DEADLINE_HOURS):
            errors["deadline"] = f"The deadline must be at least {MIN_DEADLINE_HOURS} hour from now."
        elif deadline_utc > utc_now() + timedelta(days=MAX_DEADLINE_DAYS):
            errors["deadline"] = f"The deadline can be at most {MAX_DEADLINE_DAYS} days from now."

    # --- tier 1: the group price can't be higher than the normal price ---
    if form.tier1_price.data is not None and form.tier1_price.data > product.price:
        errors["tier1_price"] = f"The starting group price can't be higher than the normal price (৳{product.price:,.0f})."

    # --- tiers 2..3: both boxes filled, more buyers and a lower price than the tier before ---
    previous_buyers, previous_price = 1, form.tier1_price.data
    for n in range(2, MAX_TIERS + 1):
        buyers = getattr(form, f"tier{n}_buyers").data
        price = getattr(form, f"tier{n}_price").data
        if buyers is None and price is None:
            # an empty tier is fine, but there can't be a gap (tier 3 without tier 2)
            later = [getattr(form, f"tier{m}_buyers").data or getattr(form, f"tier{m}_price").data
                     for m in range(n + 1, MAX_TIERS + 1)]
            if any(v is not None for v in later):
                errors[f"tier{n}_buyers"] = f"Fill in tier {n} before tier {n + 1}."
            break
        if buyers is None or price is None:
            errors[f"tier{n}_buyers" if buyers is None else f"tier{n}_price"] = \
                f"Tier {n} needs both the number of buyers and the price."
            break
        if buyers <= previous_buyers:
            errors[f"tier{n}_buyers"] = f"Tier {n} must need more buyers than tier {n - 1} ({previous_buyers})."
        elif buyers > product.stock:
            errors[f"tier{n}_buyers"] = f"Tier {n} can't need more buyers than your stock ({product.stock})."
        if previous_price is not None and price >= previous_price:
            errors[f"tier{n}_price"] = f"Tier {n} must be cheaper than tier {n - 1}."
        previous_buyers, previous_price = buyers, price

    return errors


def create_deal(product, form):
    deal = Deal(
        product_id=product.id,
        min_group_size=form.min_group_size.data,
        deadline=bd_to_utc(form.deadline.data),
        status="open",
    )
    deal.tiers = [DealTier(min_buyers=b, price=p) for b, p in read_tiers(form)]
    db.session.add(deal)
    db.session.commit()
    return deal


# ---------- seller: cancel a deal ----------

def can_cancel(deal):
    """A seller may cancel only an open deal that nobody has joined (so no money is held)."""
    return deal.status == "open" and deal.joined_count == 0


def cancel_deal(deal):
    deal.status = "cancelled"
    db.session.commit()

# ---------- closing a deal (scheduled job & admin "Close now") ----------

def _generate_refund_ref() -> str:
    return f"RFD-{uuid.uuid4().hex[:12].upper()}"


def close_deal(deal: Deal, *, forced: bool = False) -> dict:
    """
    Close an open deal:
      - If joined_count >= min_group_size: status -> "successful".
        Refund each buyer (starting_price - current_price), keeping the delivery charge intact.
      - Otherwise: status -> "failed".
        Refund each buyer their full amount_paid.
    Returns a summary dict for logging / admin flash messages.
    """
    if deal.status != "open":
        return {"deal_id": deal.id, "skipped": True, "reason": f"Already {deal.status}"}

    is_successful = deal.joined_count >= deal.min_group_size
    summary = {
        "deal_id": deal.id,
        "skipped": False,
        "forced": forced,
        "status": "successful" if is_successful else "failed",
        "participants": deal.joined_count,
        "refunded_count": 0,
        "failed_refunds": [],
    }

    if is_successful:
        final_price = Decimal(str(deal.current_price))
        starting_price = Decimal(str(deal.starting_price))
        excess_per_buyer = max(starting_price - final_price, Decimal("0.00"))
        deal.status = "successful"
    else:
        excess_per_buyer = None  # full refund
        deal.status = "failed"

    refund_outcomes = {}
    for participant in deal.participants:
        payment_tx = (
            Transaction.query.get(participant.transaction_id)
            if participant.transaction_id
            else None
        )
        # Skip if already refunded (prevents double refunds on retries)
        if payment_tx and payment_tx.escrow_status == EscrowStatus.REFUNDED:
            refund_outcomes[participant.id] = {"state": "previously_recorded"}
            continue

        if is_successful:
            refund_amount = excess_per_buyer
            description = (
                f"Tier price difference refund for Deal #{deal.id} "
                f"(unlocked ৳{final_price:,.2f})"
            )
        else:
            refund_amount = Decimal(str(participant.amount_paid))
            description = f"Full refund — Deal #{deal.id} did not reach minimum group size"

        if refund_amount <= Decimal("0.00"):
            refund_outcomes[participant.id] = {"state": "not_required"}
            continue

        try:
            stripe_refund_id = None
            if payment_tx and payment_tx.gateway_tran_id:
                refund_obj = stripe_service.refund_payment(
                    payment_tx.gateway_tran_id,
                    amount_bdt=refund_amount,
                )
                stripe_refund_id = refund_obj.id

            # Record the REFUND row in the transaction ledger
            refund_tx = Transaction(
                reference_code=_generate_refund_ref(),
                user_id=participant.buyer_id,
                deal_id=deal.id,
                transaction_type=TransactionType.REFUND,
                amount=refund_amount,
                currency=payment_tx.currency if payment_tx else "BDT",
                escrow_status=None,
                gateway_tran_id=stripe_refund_id,
                description=description,
            )
            db.session.add(refund_tx)

            # On a failed deal, mark the buyer's original PAYMENT as Refunded
            # On a successful deal, keep it Held until delivery is confirmed
            if not is_successful and payment_tx:
                payment_tx.escrow_status = EscrowStatus.REFUNDED

            summary["refunded_count"] += 1
            refund_outcomes[participant.id] = {
                "state": "gateway_recorded" if stripe_refund_id else "ledger_only",
                "amount": refund_amount,
                "reference": stripe_refund_id,
            }
        except Exception as exc:
            refund_outcomes[participant.id] = {
                "state": "not_confirmed", "amount": refund_amount,
            }
            summary["failed_refunds"].append(
                {"participant_id": participant.id, "buyer_id": participant.buyer_id, "error": str(exc)}
            )

    db.session.commit()
    email_notifications.safe_send(email_notifications.send_deal_results, deal, refund_outcomes)
    notification_service.notify_deal_result(deal)
    return summary


def close_expired_deals() -> list[dict]:
    """Find all open deals whose deadline has passed and close them."""
    expired_deals = (
        Deal.query
        .filter(Deal.status == "open", Deal.deadline <= utc_now())
        .all()
    )
    return [close_deal(deal, forced=False) for deal in expired_deals]