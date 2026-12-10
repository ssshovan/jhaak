"""SSLCommerz deal checkout, validation, and escrow recording (SCRUM-27..29)."""
from decimal import Decimal
from flask import Blueprint, flash, redirect, request, url_for
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from app.extensions import csrf, db
from app.models.deal import Deal, DealParticipant
from app.models.transaction import EscrowStatus, Transaction, TransactionType
from app.services import deal_service, delivery_service, sslcommerz_service, transaction_service

payments_bp = Blueprint("payments", __name__, url_prefix="/payments")


def _record_validated_join(deal_id: int, buyer_id: int, tran_id: str, paid_amount: Decimal) -> bool:
    """Idempotently record the Held payment and add the buyer to DealParticipant."""
    # 1. Idempotency guard (in case both IPN and browser success_url fire)
    existing_tx = Transaction.query.filter_by(gateway_tran_id=tran_id).first()
    if existing_tx:
        return True

    deal = db.session.get(Deal, deal_id)
    if deal is None or not deal.is_joinable:
        return False

    already_joined = DealParticipant.query.filter_by(deal_id=deal_id, buyer_id=buyer_id).first()
    if already_joined:
        return True

    tx = Transaction(
        reference_code=transaction_service.generate_reference_code(TransactionType.PAYMENT),
        user_id=buyer_id,
        deal_id=deal.id,
        transaction_type=TransactionType.PAYMENT,
        amount=paid_amount,
        currency="BDT",
        escrow_status=EscrowStatus.HELD,
        gateway_tran_id=tran_id,
        description=f"Escrow payment for Deal #{deal.id} ({deal.product.name})",
    )
    db.session.add(tx)
    db.session.flush()  # populates tx.id before creating participant

    participant = DealParticipant(
        deal_id=deal.id,
        buyer_id=buyer_id,
        amount_paid=paid_amount,
        transaction_id=tx.id,
    )
    db.session.add(participant)

    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        return False

    return True


@payments_bp.route("/deals/<int:deal_id>/checkout", methods=["POST"])
@login_required
def start_deal_checkout(deal_id):
    if current_user.role != "buyer":
        flash("Only buyer accounts can join group deals.", "warning")
        return redirect(url_for("deals.detail", deal_id=deal_id))

    deal = db.session.get(Deal, deal_id)
    if deal is None or not deal.is_joinable:
        flash("This group deal is no longer open.", "warning")
        return redirect(url_for("deals.index"))

    if not deal.product.in_stock:
        flash("Sorry, this product is currently out of stock.", "warning")
        return redirect(url_for("deals.detail", deal_id=deal_id))

    if deal_service.has_joined(deal, current_user):
        flash("You have already joined this deal.", "info")
        return redirect(url_for("deals.detail", deal_id=deal_id))

    selection = delivery_service.get_selection(current_user.id)
    if selection is None:
        flash("Please choose a pickup point or delivery address before joining.", "warning")
        return redirect(url_for("deals.detail", deal_id=deal_id))

    total_amount = Decimal(str(deal.starting_price)) + Decimal(str(selection.delivery_charge))
    tran_id = sslcommerz_service.generate_gateway_tran_id(deal.id, current_user.id)

    try:
        gateway_url = sslcommerz_service.initiate_deal_payment(
            tran_id=tran_id,
            total_amount=total_amount,
            deal=deal,
            buyer=current_user,
            selection=selection,
            success_url=url_for("payments.sslcommerz_success", _external=True),
            fail_url=url_for("payments.sslcommerz_fail", _external=True),
            cancel_url=url_for("payments.sslcommerz_cancel", _external=True),
            ipn_url=url_for("payments.sslcommerz_ipn", _external=True),
        )
    except Exception as exc:
        flash(f"Could not connect to SSLCommerz: {exc}", "danger")
        return redirect(url_for("deals.detail", deal_id=deal_id))

    return redirect(gateway_url)


@payments_bp.route("/sslcommerz/success", methods=["POST"])
@csrf.exempt
def sslcommerz_success():
    val_id = request.form.get("val_id")
    tran_id = request.form.get("tran_id", "")
    deal_id = request.form.get("value_a", type=int)
    buyer_id = request.form.get("value_b", type=int)
    expected_amount = Decimal(request.form.get("value_c") or "0.00")

    if not val_id or not deal_id or not buyer_id:
        flash("Invalid payment callback received.", "danger")
        return redirect(url_for("deals.index"))

    try:
        validation = sslcommerz_service.validate_payment(val_id)
    except Exception:
        flash("Payment verification failed. Contact support if charged.", "danger")
        return redirect(url_for("deals.detail", deal_id=deal_id))

    status = validation.get("status")
    validated_tran_id = validation.get("tran_id")
    paid_amount = Decimal(str(validation.get("amount") or "0.00"))

    if (
        status in ("VALID", "VALIDATED")
        and validated_tran_id == tran_id
        and paid_amount == expected_amount
    ):
        ok = _record_validated_join(deal_id, buyer_id, tran_id, paid_amount)
        if ok:
            flash("Payment validated! You joined the deal and your funds are held in escrow.", "success")
        else:
            flash("Payment received, but the deal could not be joined (closed or duplicate).", "warning")
    else:
        flash("Payment validation mismatch. Your join was not completed.", "danger")

    return redirect(url_for("deals.detail", deal_id=deal_id))


@payments_bp.route("/sslcommerz/ipn", methods=["POST"])
@csrf.exempt
def sslcommerz_ipn():
    """Server-to-server Instant Payment Notification backup."""
    if request.form.get("status") != "VALID":
        return ("IGNORED", 200)

    val_id = request.form.get("val_id")
    tran_id = request.form.get("tran_id", "")
    deal_id = request.form.get("value_a", type=int)
    buyer_id = request.form.get("value_b", type=int)
    expected_amount = Decimal(request.form.get("value_c") or "0.00")

    if not (val_id and deal_id and buyer_id):
        return ("INVALID", 400)

    validation = sslcommerz_service.validate_payment(val_id)
    paid_amount = Decimal(str(validation.get("amount") or "0.00"))
    if (
        validation.get("status") in ("VALID", "VALIDATED")
        and validation.get("tran_id") == tran_id
        and paid_amount == expected_amount
    ):
        _record_validated_join(deal_id, buyer_id, tran_id, paid_amount)

    return ("OK", 200)


@payments_bp.route("/sslcommerz/fail", methods=["POST"])
@csrf.exempt
def sslcommerz_fail():
    deal_id = request.form.get("value_a", type=int)
    flash("Payment failed. No money was deducted.", "danger")
    if deal_id:
        return redirect(url_for("deals.detail", deal_id=deal_id))
    return redirect(url_for("deals.index"))


@payments_bp.route("/sslcommerz/cancel", methods=["POST"])
@csrf.exempt
def sslcommerz_cancel():
    deal_id = request.form.get("value_a", type=int)
    flash("Payment was cancelled.", "warning")
    if deal_id:
        return redirect(url_for("deals.detail", deal_id=deal_id))
    return redirect(url_for("deals.index"))