"""Escrow release on delivery confirmation and seller earnings reporting."""

from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func

from app.extensions import db
from app.models.deal import Deal, DealParticipant
from app.models.order import Order
from app.models.product import Product
from app.models.transaction import EscrowStatus, Transaction, TransactionType
from app.services.transaction_service import generate_reference_code

COMMISSION_RATE = Decimal("0.05")  # 5% platform commission


def _round_money(value: Decimal | float | str) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _find_held_payment(participant: DealParticipant) -> Transaction | None:
    """Locate and lock the buyer's Held PAYMENT transaction for this participant."""
    if participant.transaction_id is not None:
        return (
            Transaction.query.filter_by(
                id=participant.transaction_id,
                transaction_type=TransactionType.PAYMENT,
                escrow_status=EscrowStatus.HELD,
            )
            .with_for_update()
            .first()
        )

    # Fallback for older/seeded participants without transaction_id linked
    return (
        Transaction.query.filter_by(
            user_id=participant.buyer_id,
            deal_id=participant.deal_id,
            transaction_type=TransactionType.PAYMENT,
            escrow_status=EscrowStatus.HELD,
        )
        .order_by(Transaction.created_at.desc())
        .with_for_update()
        .first()
    )


def release_order_escrow(order: Order, *, commit: bool = False) -> dict:
    """Release held escrow to the seller minus a 5% platform commission.

    Caller should call this inside confirm_received() so the order confirmation,
    escrow status update, payout row, and commission row commit atomically.
    """
    participant = order.participant
    deal = participant.deal
    seller = deal.product.seller

    held_payment = _find_held_payment(participant)
    if held_payment is None:
        raise ValueError("No held escrow payment found for this order.")

    # Use the best unlocked tier price (excludes delivery_charge)
    gross_amount = _round_money(deal.current_price)
    commission_amount = _round_money(gross_amount * COMMISSION_RATE)
    payout_amount = gross_amount - commission_amount

    held_payment.escrow_status = EscrowStatus.RELEASED

    payout_tx = Transaction(
        reference_code=generate_reference_code(TransactionType.PAYOUT),
        user_id=seller.id,
        deal_id=deal.id,
        transaction_type=TransactionType.PAYOUT,
        amount=payout_amount,
        currency=held_payment.currency or "BDT",
        escrow_status=None,
        description=(
            f"Seller payout for Order #{order.id} "
            f"(Deal #{deal.id}, after 5% commission)"
        ),
    )

    commission_tx = Transaction(
        reference_code=generate_reference_code(TransactionType.COMMISSION),
        user_id=seller.id,
        deal_id=deal.id,
        transaction_type=TransactionType.COMMISSION,
        amount=commission_amount,
        currency=held_payment.currency or "BDT",
        escrow_status=None,
        description=(
            f"5% platform commission for Order #{order.id} "
            f"(Deal #{deal.id})"
        ),
    )

    db.session.add_all([payout_tx, commission_tx])
    if commit:
        db.session.commit()

    return {
        "order_id": order.id,
        "deal_id": deal.id,
        "gross_amount": gross_amount,
        "payout_amount": payout_amount,
        "commission_amount": commission_amount,
        "payout_ref": payout_tx.reference_code,
        "commission_ref": commission_tx.reference_code,
    }


def get_seller_earnings_report(seller_id: int, months_back: int = 6) -> dict:
    """Build summary KPIs, Chart.js series, and ledger rows for a seller."""
    cutoff = datetime.utcnow() - timedelta(days=months_back * 31)

    total_payouts = _round_money(
        db.session.query(func.coalesce(func.sum(Transaction.amount), 0))
        .filter(
            Transaction.user_id == seller_id,
            Transaction.transaction_type == TransactionType.PAYOUT,
        )
        .scalar()
    )

    total_commission = _round_money(
        db.session.query(func.coalesce(func.sum(Transaction.amount), 0))
        .filter(
            Transaction.user_id == seller_id,
            Transaction.transaction_type == TransactionType.COMMISSION,
        )
        .scalar()
    )

    # Pending escrow: orders belonging to this seller not yet buyer-confirmed
    # whose buyer payment is still Held.
    pending_escrow_rows = (
        db.session.query(Deal.id, DealParticipant.id, Order.id)
        .join(Product, Deal.product_id == Product.id)
        .join(DealParticipant, DealParticipant.deal_id == Deal.id)
        .join(Order, Order.participant_id == DealParticipant.id)
        .filter(
            Product.seller_id == seller_id,
            Order.buyer_confirmed_at.is_(None),
        )
        .all()
    )
    pending_escrow = Decimal("0.00")
    for deal_id, _, _ in pending_escrow_rows:
        deal = db.session.get(Deal, deal_id)
        if deal:
            pending_escrow += _round_money(deal.current_price)

    # Monthly breakdown for Chart.js (MySQL DATE_FORMAT)
    monthly_rows = (
        db.session.query(
            func.date_format(Transaction.created_at, "%Y-%m").label("month"),
            Transaction.transaction_type,
            func.sum(Transaction.amount).label("total"),
        )
        .filter(
            Transaction.user_id == seller_id,
            Transaction.transaction_type.in_(
                [TransactionType.PAYOUT, TransactionType.COMMISSION]
            ),
            Transaction.created_at >= cutoff,
        )
        .group_by("month", Transaction.transaction_type)
        .order_by("month")
        .all()
    )

    labels = sorted({row.month for row in monthly_rows})
    payout_map = {
        row.month: float(row.total)
        for row in monthly_rows
        if row.transaction_type == TransactionType.PAYOUT
    }
    commission_map = {
        row.month: float(row.total)
        for row in monthly_rows
        if row.transaction_type == TransactionType.COMMISSION
    }

    chart_data = {
        "labels": labels,
        "payouts": [payout_map.get(m, 0.0) for m in labels],
        "commissions": [commission_map.get(m, 0.0) for m in labels],
    }

    transactions = (
        Transaction.query.filter(
            Transaction.user_id == seller_id,
            Transaction.transaction_type.in_(
                [TransactionType.PAYOUT, TransactionType.COMMISSION]
            ),
        )
        .order_by(Transaction.created_at.desc())
        .limit(50)
        .all()
    )

    return {
        "gross_released": total_payouts + total_commission,
        "total_payouts": total_payouts,
        "total_commission": total_commission,
        "pending_escrow": _round_money(pending_escrow),
        "chart_data": chart_data,
        "transactions": transactions,
    }