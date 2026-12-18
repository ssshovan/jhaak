
"""Stripe Checkout deal payment, validation, and order creation."""

from decimal import Decimal, InvalidOperation
from uuid import uuid4

import stripe

from flask import (
    Blueprint,
    current_app,
    flash,
    redirect,
    request,
    url_for,
)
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
    email_notifications,
    notification_service,
    order_service,
    stripe_service,
    transaction_service,
)


payments_bp = Blueprint(
    "payments",
    __name__,
    url_prefix="/payments"
)


# --------------------------------------------------
# STRIPE OBJECT HELPER
# --------------------------------------------------

def _stripe_to_dict(value):
    """
    Safely convert StripeObject or dictionary into
    a normal Python dictionary.
    """

    if value is None:
        return {}

    if isinstance(value, dict):
        return value

    if hasattr(value, "to_dict"):
        return value.to_dict()

    return dict(value)


# --------------------------------------------------
# RECORD VALIDATED PAYMENT
# --------------------------------------------------

def _record_validated_join(
    deal_id: int,
    buyer_id: int,
    tran_id: str,
    paid_amount: Decimal,
    checkout_token: str,
) -> bool:

    """
    Record payment, participant, and order atomically.

    Both browser success redirect and webhook use
    this function.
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

        # Verify saved checkout information.

        if (
            checkout.deal_id != deal_id
            or checkout.buyer_id != buyer_id
            or Decimal(str(checkout.expected_amount))
            != paid_amount
        ):
            return False

        # Idempotency: prevent duplicate transactions.

        existing_tx = Transaction.query.filter_by(
            gateway_tran_id=tran_id
        ).first()

        if existing_tx:

            if (
                existing_tx.user_id != buyer_id
                or existing_tx.deal_id != deal_id
                or Decimal(str(existing_tx.amount))
                != paid_amount
            ):
                return False

            participant = DealParticipant.query.filter_by(
                transaction_id=existing_tx.id
            ).first()

            if participant is None:
                return False

            # Recover missing order if necessary.

            order_service.create_order_for_participant(
                participant,
                checkout,
            )

            checkout.status = "completed"

            db.session.commit()

            return True

        # Check deal availability.

        deal = db.session.get(Deal, deal_id)

        if deal is None or not deal.is_joinable:
            return False

        # Prevent duplicate buyer participation.

        already_joined = DealParticipant.query.filter_by(
            deal_id=deal_id,
            buyer_id=buyer_id,
        ).first()

        if already_joined:
            return False

        # 1. Create PAYMENT transaction.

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

        # 3. Automatically create order.

        order = order_service.create_order_for_participant(
            participant,
            checkout,
        )

        # 4. Mark checkout completed.

        checkout.status = "completed"

        # 5. Commit all records together.

        db.session.commit()

        # Send the payment receipt only after a successful commit.
        try:
            email_notifications.send_payment_receipt(order, tx)
        except Exception:
            current_app.logger.warning("Payment receipt email failed.")

        # 6. Notify buyers.
        # Notification failure must not undo payment.

        try:
            notification_service.notify_deal_progress(deal)

        except Exception:
            current_app.logger.exception(
                "Deal progress notification failed."
            )

        return True

    except IntegrityError:

        db.session.rollback()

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


# --------------------------------------------------
# CHECKOUT STATUS
# --------------------------------------------------

def _mark_checkout_status(token, status):

    """Update checkout status without overwriting completion."""

    if not token:
        return

    checkout = PendingCheckout.query.filter_by(
        token=token
    ).first()

    if checkout is None:
        return

    if checkout.status == "completed":
        return

    checkout.status = status

    db.session.commit()


# --------------------------------------------------
# START STRIPE CHECKOUT
# --------------------------------------------------

@payments_bp.route(
    "/deals/<int:deal_id>/checkout",
    methods=["POST"]
)
@login_required
def start_deal_checkout(deal_id):

    if current_user.role != "buyer":

        flash(
            "Only buyer accounts can join group deals.",
            "warning",
        )

        return redirect(
            url_for("deals.detail", deal_id=deal_id)
        )

    deal = db.session.get(Deal, deal_id)

    if deal is None or not deal.is_joinable:

        flash(
            "This group deal is no longer open.",
            "warning",
        )

        return redirect(url_for("deals.index"))

    if not deal.product.in_stock:

        flash(
            "Sorry, this product is currently out of stock.",
            "warning",
        )

        return redirect(
            url_for("deals.detail", deal_id=deal_id)
        )

    if deal_service.has_joined(deal, current_user):

        flash(
            "You have already joined this deal.",
            "info",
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
            "warning",
        )

        return redirect(url_for("delivery.index"))

    total_amount = (
        Decimal(str(deal.starting_price))
        + Decimal(str(selection.delivery_charge))
    )

    checkout_token = uuid4().hex

    # Stripe replaces this placeholder with session ID.

    success_url = (
        url_for(
            "payments.stripe_success",
            _external=True,
        )
        + "?session_id={CHECKOUT_SESSION_ID}"
    )

    cancel_url = url_for(
        "payments.stripe_cancel",
        deal_id=deal.id,
        token=checkout_token,
        _external=True,
    )

    try:

        session = stripe_service.create_deal_checkout_session(
            deal=deal,
            buyer=current_user,
            selection=selection,
            total_amount=total_amount,
            checkout_token=checkout_token,
            success_url=success_url,
            cancel_url=cancel_url,
        )

    except Exception:

        current_app.logger.exception(
            "Could not create Stripe checkout session."
        )

        flash(
            "Could not start Stripe checkout. Please try again.",
            "danger",
        )

        return redirect(
            url_for("deals.detail", deal_id=deal_id)
        )

    # Save checkout snapshot.

    checkout = PendingCheckout(
        token=checkout_token,
        gateway_tran_id=session.id,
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

        current_app.logger.exception(
            "Could not save pending checkout."
        )

        flash(
            "Could not create your checkout. Please try again.",
            "danger",
        )

        return redirect(
            url_for("deals.detail", deal_id=deal_id)
        )

    return redirect(session.url, code=303)


# --------------------------------------------------
# STRIPE SUCCESS CALLBACK
# --------------------------------------------------

@payments_bp.route(
    "/stripe/success",
    methods=["GET"]
)
@login_required
def stripe_success():

    session_id = request.args.get("session_id")

    if not session_id:

        flash(
            "Missing payment session ID.",
            "danger",
        )

        return redirect(url_for("deals.index"))

    # Retrieve session from Stripe.

    try:

        session = stripe_service.retrieve_session(
            session_id
        )

        # IMPORTANT:
        # StripeObject is NOT a normal Python dictionary.

        session_data = _stripe_to_dict(session)

        meta = _stripe_to_dict(
            session_data.get("metadata")
        )

    except Exception:

        current_app.logger.exception(
            "Stripe session retrieval failed."
        )

        flash(
            "Payment verification failed. Contact support if charged.",
            "danger",
        )

        return redirect(url_for("deals.index"))

    # Read and validate payment metadata.

    try:

        deal_id = int(
            meta.get("deal_id") or 0
        )

        buyer_id = int(
            meta.get("buyer_id") or 0
        )

        expected_amount = Decimal(
            str(meta.get("expected_amount") or "0.00")
        )

        checkout_token = (
            meta.get("checkout_token") or ""
        )

        amount_total = (
            session_data.get("amount_total") or 0
        )

        paid_amount = (
            Decimal(str(amount_total))
            / Decimal("100")
        )

        stripe_session_id = (
            session_data.get("id") or session_id
        )

        payment_status = session_data.get(
            "payment_status"
        )

    except (ValueError, InvalidOperation, TypeError):

        current_app.logger.exception(
            "Invalid Stripe payment metadata."
        )

        flash(
            "Invalid payment metadata received.",
            "danger",
        )

        return redirect(url_for("deals.index"))

    # Validate payment.

    if (
        payment_status == "paid"
        and deal_id
        and buyer_id == current_user.id
        and checkout_token
        and paid_amount == expected_amount
    ):

        try:

            ok = _record_validated_join(
                deal_id,
                buyer_id,
                stripe_session_id,
                paid_amount,
                checkout_token,
            )

        except Exception:

            current_app.logger.exception(
                "Failed to record validated Stripe payment."
            )

            flash(
                "Payment was received, but order recording failed. "
                "Please contact support. Do not pay again.",
                "warning",
            )

            return redirect(
                url_for(
                    "deals.detail",
                    deal_id=deal_id,
                )
            )

        if ok:

            flash(
                "Payment validated! You joined the deal "
                "and your order was created.",
                "success",
            )

        else:

            flash(
                "Payment was validated, but the order could not "
                "be recorded. Please contact support.",
                "warning",
            )

    else:

        flash(
            "Payment validation mismatch. "
            "Your join was not completed.",
            "danger",
        )

    if deal_id:

        return redirect(
            url_for(
                "deals.detail",
                deal_id=deal_id,
            )
        )

    return redirect(url_for("deals.index"))


# --------------------------------------------------
# STRIPE CANCEL CALLBACK
# --------------------------------------------------

@payments_bp.route(
    "/stripe/cancel/<int:deal_id>",
    methods=["GET"]
)
@login_required
def stripe_cancel(deal_id):

    _mark_checkout_status(
        request.args.get("token"),
        "cancelled",
    )

    flash(
        "Payment was cancelled. No money was charged.",
        "warning",
    )

    return redirect(
        url_for(
            "deals.detail",
            deal_id=deal_id,
        )
    )


# --------------------------------------------------
# STRIPE WEBHOOK
# --------------------------------------------------

@payments_bp.route(
    "/stripe/webhook",
    methods=["POST"]
)
@csrf.exempt
def stripe_webhook():

    """
    Optional server-to-server backup.

    Requires STRIPE_WEBHOOK_SECRET in .env.
    """

    webhook_secret = current_app.config.get(
        "STRIPE_WEBHOOK_SECRET"
    )

    if not webhook_secret:
        return ("IGNORED", 200)

    payload = request.get_data()

    sig_header = request.headers.get(
        "Stripe-Signature"
    )

    try:

        event = stripe.Webhook.construct_event(
            payload,
            sig_header,
            webhook_secret,
        )

        event_data = _stripe_to_dict(event)

    except Exception:

        current_app.logger.exception(
            "Invalid Stripe webhook signature or payload."
        )

        return ("INVALID_SIGNATURE", 400)

    if event_data.get("type") == "checkout.session.completed":

        event_content = _stripe_to_dict(
            event_data.get("data")
        )

        session_data = _stripe_to_dict(
            event_content.get("object")
        )

        if session_data.get("payment_status") == "paid":

            meta = _stripe_to_dict(
                session_data.get("metadata")
            )

            try:

                deal_id = int(
                    meta.get("deal_id") or 0
                )

                buyer_id = int(
                    meta.get("buyer_id") or 0
                )

                checkout_token = (
                    meta.get("checkout_token") or ""
                )

                expected_amount = Decimal(
                    str(
                        meta.get("expected_amount")
                        or "0.00"
                    )
                )

                paid_amount = (
                    Decimal(
                        str(
                            session_data.get("amount_total")
                            or 0
                        )
                    )
                    / Decimal("100")
                )

                stripe_session_id = (
                    session_data.get("id") or ""
                )

            except (
                ValueError,
                InvalidOperation,
                TypeError,
            ):

                return ("INVALID", 400)

            if (
                deal_id
                and buyer_id
                and checkout_token
                and stripe_session_id
                and paid_amount == expected_amount
            ):

                try:

                    ok = _record_validated_join(
                        deal_id,
                        buyer_id,
                        stripe_session_id,
                        paid_amount,
                        checkout_token,
                    )

                except Exception:

                    current_app.logger.exception(
                        "Stripe webhook payment recording failed."
                    )

                    return ("RETRY", 500)

                if not ok:
                    return ("NOT_RECORDED", 409)

    return ("OK", 200)
