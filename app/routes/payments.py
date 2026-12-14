
"""SSLCommerz deal checkout, validation and order creation."""

from decimal import Decimal, InvalidOperation
from uuid import uuid4

from flask import Blueprint, flash, redirect, request, url_for
from flask_login import current_user, login_required
from sqlalchemy.exc import IntegrityError

from app.extensions import csrf, db

from app.models.deal import Deal, DealParticipant
from app.models.order import Order
from app.models.pending_checkout import PendingCheckout
from app.models.transaction import (
    EscrowStatus,
    Transaction,
    TransactionType,
)

from app.services import (
    deal_service,
    delivery_service,
    notification_service,
    order_service,
    sslcommerz_service,
    transaction_service,
)


payments_bp = Blueprint(
    "payments",
    __name__,
    url_prefix="/payments"
)


def _record_validated_join(
    deal_id: int,
    buyer_id: int,
    tran_id: str,
    paid_amount: Decimal,
    checkout_token: str,
) -> bool:
    """
    Record payment, participant and order atomically.

    Both browser success callback and IPN use this function.
    """

    try:
        checkout = (
            PendingCheckout.query
            .filter_by(
                token=checkout_token,
                gateway_tran_id=tran_id,
            )
            .with_for_update()
            .first()
        )

        if checkout is None:
            return False

        # Verify callback metadata against saved checkout.
        if (
            checkout.deal_id != deal_id
            or checkout.buyer_id != buyer_id
            or Decimal(str(checkout.expected_amount)) != paid_amount
        ):
            return False

        # Idempotency: handle duplicate payment callbacks.
        existing_tx = Transaction.query.filter_by(
            gateway_tran_id=tran_id
        ).first()

        if existing_tx:

            if (
                existing_tx.user_id != buyer_id
                or existing_tx.deal_id != deal_id
                or Decimal(str(existing_tx.amount)) != paid_amount
            ):
                return False

            participant = DealParticipant.query.filter_by(
                transaction_id=existing_tx.id
            ).first()

            if participant is None:
                return False

            # Recover an order if it was not previously created.
            order_service.create_order_for_participant(
                participant,
                checkout
            )

            checkout.status = "completed"

            db.session.commit()

            return True

        # Check the deal.
        deal = db.session.get(Deal, deal_id)

        if deal is None or not deal.is_joinable:
            return False

        # Prevent the same buyer joining the same deal twice.
        already_joined = DealParticipant.query.filter_by(
            deal_id=deal_id,
            buyer_id=buyer_id,
        ).first()

        if already_joined:
            return False

        # 1. Create held transaction.
        tx = Transaction(
            reference_code=(
                transaction_service.generate_reference_code(
                    TransactionType.PAYMENT
                )
            ),
            user_id=buyer_id,
            deal_id=deal.id,
            transaction_type=TransactionType.PAYMENT,
            amount=paid_amount,
            currency="BDT",
            escrow_status=EscrowStatus.HELD,
            gateway_tran_id=tran_id,
            description=(
                f"Escrow payment for Deal #{deal.id} "
                f"({deal.product.name})"
            ),
        )

        db.session.add(tx)
        db.session.flush()

        # 2. Create deal participant.
        participant = DealParticipant(
            deal_id=deal.id,
            buyer_id=buyer_id,
            amount_paid=paid_amount,
            transaction_id=tx.id,
        )

        db.session.add(participant)
        db.session.flush()

        # 3. Automatically create order from checkout snapshot.
        order_service.create_order_for_participant(
            participant,
            checkout
        )

        # 4. Mark checkout completed.
        checkout.status = "completed"

        # 5. Commit all records together.
        db.session.commit()

        # 6. Module 3 (SCRUM-38): tell every buyer in this deal the new numbers
        #    ("2 more buyers needed!"). An alert problem must never undo a payment.
        try:
            notification_service.notify_deal_progress(deal)
        except Exception:
            db.session.rollback()

        return True

    except IntegrityError:

        db.session.rollback()

        # A concurrent callback may already have completed everything.
        existing_tx = Transaction.query.filter_by(
            gateway_tran_id=tran_id
        ).first()

        if existing_tx:
            participant = DealParticipant.query.filter_by(
                transaction_id=existing_tx.id
            ).first()

            if participant:
                existing_order = Order.query.filter_by(
                    participant_id=participant.id
                ).first()

                if existing_order:
                    return True

        return False

    except Exception:
        db.session.rollback()
        raise


def _mark_checkout_status(token, tran_id, status):
    """Update failed/cancelled checkout without overwriting completion."""

    if not token or not tran_id:
        return

    checkout = PendingCheckout.query.filter_by(
        token=token,
        gateway_tran_id=tran_id,
    ).first()

    if checkout is None:
        return

    if checkout.status == "completed":
        return

    checkout.status = status
    db.session.commit()


@payments_bp.route(
    "/deals/<int:deal_id>/checkout",
    methods=["POST"]
)
@login_required
def start_deal_checkout(deal_id):

    if current_user.role != "buyer":
        flash(
            "Only buyer accounts can join group deals.",
            "warning"
        )
        return redirect(
            url_for("deals.detail", deal_id=deal_id)
        )

    deal = db.session.get(Deal, deal_id)

    if deal is None or not deal.is_joinable:
        flash(
            "This group deal is no longer open.",
            "warning"
        )
        return redirect(url_for("deals.index"))

    if not deal.product.in_stock:
        flash(
            "Sorry, this product is currently out of stock.",
            "warning"
        )
        return redirect(
            url_for("deals.detail", deal_id=deal_id)
        )

    if deal_service.has_joined(deal, current_user):
        flash(
            "You have already joined this deal.",
            "info"
        )
        return redirect(
            url_for("deals.detail", deal_id=deal_id)
        )

    selection = delivery_service.get_selection(
        current_user.id
    )

    if selection is None:
        flash(
            "Please choose your delivery option first.",
            "warning"
        )
        return redirect(url_for("delivery.index"))

    total_amount = (
        Decimal(str(deal.starting_price))
        + Decimal(str(selection.delivery_charge))
    )

    tran_id = sslcommerz_service.generate_gateway_tran_id(
        deal.id,
        current_user.id
    )

    checkout_token = uuid4().hex

    # Save the original delivery information before payment.
    checkout = PendingCheckout(
        token=checkout_token,
        gateway_tran_id=tran_id,

        deal_id=deal.id,
        buyer_id=current_user.id,

        delivery_selection_id=selection.id,
        pickup_point_id=selection.pickup_point_id,

        delivery_method=selection.delivery_method,
        delivery_region=selection.region,
        delivery_address=selection.address,
        delivery_charge=selection.delivery_charge,

        expected_amount=total_amount,
        status="pending",
    )

    try:
        db.session.add(checkout)
        db.session.commit()

    except IntegrityError:
        db.session.rollback()

        flash(
            "Could not create your checkout. Please try again.",
            "danger"
        )

        return redirect(
            url_for("deals.detail", deal_id=deal_id)
        )

    try:

        gateway_url = sslcommerz_service.initiate_deal_payment(
            tran_id=tran_id,
            total_amount=total_amount,
            deal=deal,
            buyer=current_user,
            selection=selection,
            checkout_token=checkout_token,

            success_url=url_for(
                "payments.sslcommerz_success",
                _external=True
            ),

            fail_url=url_for(
                "payments.sslcommerz_fail",
                _external=True
            ),

            cancel_url=url_for(
                "payments.sslcommerz_cancel",
                _external=True
            ),

            ipn_url=url_for(
                "payments.sslcommerz_ipn",
                _external=True
            ),
        )

    except Exception as exc:

        checkout.status = "failed"
        db.session.commit()

        flash(
            f"Could not connect to SSLCommerz: {exc}",
            "danger"
        )

        return redirect(
            url_for("deals.detail", deal_id=deal_id)
        )

    return redirect(gateway_url)


@payments_bp.route(
    "/sslcommerz/success",
    methods=["POST"]
)
@csrf.exempt
def sslcommerz_success():

    val_id = request.form.get("val_id")
    tran_id = request.form.get("tran_id", "")

    deal_id = request.form.get("value_a", type=int)
    buyer_id = request.form.get("value_b", type=int)

    checkout_token = request.form.get("value_d", "")

    try:
        expected_amount = Decimal(
            request.form.get("value_c") or "0.00"
        )

    except InvalidOperation:
        flash(
            "Invalid payment amount received.",
            "danger"
        )
        return redirect(url_for("deals.index"))

    if not (
        val_id
        and tran_id
        and deal_id
        and buyer_id
        and checkout_token
    ):
        flash(
            "Invalid payment callback received.",
            "danger"
        )
        return redirect(url_for("deals.index"))

    try:
        validation = sslcommerz_service.validate_payment(
            val_id
        )

    except Exception:
        flash(
            "Payment verification failed. Contact support if charged.",
            "danger"
        )

        return redirect(
            url_for("deals.detail", deal_id=deal_id)
        )

    try:
        paid_amount = Decimal(
            str(validation.get("amount") or "0.00")
        )

    except InvalidOperation:
        paid_amount = Decimal("0.00")

    if (
        validation.get("status") in ("VALID", "VALIDATED")
        and validation.get("tran_id") == tran_id
        and paid_amount == expected_amount
    ):

        ok = _record_validated_join(
            deal_id,
            buyer_id,
            tran_id,
            paid_amount,
            checkout_token,
        )

        if ok:
            flash(
                "Payment validated! You joined the deal and your order was created.",
                "success"
            )

        else:
            flash(
                "Payment was validated, but the order could not be recorded. Please contact support.",
                "warning"
            )

    else:
        flash(
            "Payment validation mismatch. Your join was not completed.",
            "danger"
        )

    return redirect(
        url_for("deals.detail", deal_id=deal_id)
    )


@payments_bp.route(
    "/sslcommerz/ipn",
    methods=["POST"]
)
@csrf.exempt
def sslcommerz_ipn():
    """Server-to-server payment notification."""

    if request.form.get("status") != "VALID":
        return ("IGNORED", 200)

    val_id = request.form.get("val_id")
    tran_id = request.form.get("tran_id", "")

    deal_id = request.form.get("value_a", type=int)
    buyer_id = request.form.get("value_b", type=int)

    checkout_token = request.form.get("value_d", "")

    try:
        expected_amount = Decimal(
            request.form.get("value_c") or "0.00"
        )

    except InvalidOperation:
        return ("INVALID_AMOUNT", 400)

    if not (
        val_id
        and tran_id
        and deal_id
        and buyer_id
        and checkout_token
    ):
        return ("INVALID", 400)

    try:
        validation = sslcommerz_service.validate_payment(
            val_id
        )

        paid_amount = Decimal(
            str(validation.get("amount") or "0.00")
        )

    except Exception:
        return ("VALIDATION_ERROR", 500)

    if (
        validation.get("status") not in ("VALID", "VALIDATED")
        or validation.get("tran_id") != tran_id
        or paid_amount != expected_amount
    ):
        return ("PAYMENT_MISMATCH", 400)

    ok = _record_validated_join(
        deal_id,
        buyer_id,
        tran_id,
        paid_amount,
        checkout_token,
    )

    if not ok:
        return ("NOT_RECORDED", 409)

    return ("OK", 200)


@payments_bp.route(
    "/sslcommerz/fail",
    methods=["POST"]
)
@csrf.exempt
def sslcommerz_fail():

    deal_id = request.form.get("value_a", type=int)

    _mark_checkout_status(
        request.form.get("value_d"),
        request.form.get("tran_id", ""),
        "failed"
    )

    flash(
        "Payment failed. No money was deducted.",
        "danger"
    )

    if deal_id:
        return redirect(
            url_for("deals.detail", deal_id=deal_id)
        )

    return redirect(url_for("deals.index"))


@payments_bp.route(
    "/sslcommerz/cancel",
    methods=["POST"]
)
@csrf.exempt
def sslcommerz_cancel():

    deal_id = request.form.get("value_a", type=int)

    _mark_checkout_status(
        request.form.get("value_d"),
        request.form.get("tran_id", ""),
        "cancelled"
    )

    flash(
        "Payment was cancelled.",
        "warning"
    )

    if deal_id:
        return redirect(
            url_for("deals.detail", deal_id=deal_id)
        )

    return redirect(url_for("deals.index"))
