"""Buyer order tracking, conversations and seller reviews."""

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from flask_login import current_user
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models.order import Order
from app.services import order_service, review_service
from app.utils.decorators import role_required


buyer_orders_bp = Blueprint(
    "buyer_orders",
    __name__,
    url_prefix="/buyer/orders",
)


# ==========================================
# BUYER ORDER LIST
# ==========================================

@buyer_orders_bp.route("/", methods=["GET"])
@role_required("buyer")
def index():

    orders = order_service.get_buyer_orders(
        current_user.id
    )

    late_order_ids = {
        order.id
        for order in orders
        if order_service.is_order_late(order)
    }

    return render_template(
        "orders/buyer_index.html",
        orders=orders,
        late_order_ids=late_order_ids,
    )


# ==========================================
# BUYER ORDER DETAILS
# ==========================================

@buyer_orders_bp.route("/<int:order_id>", methods=["GET"])
@role_required("buyer")
def detail(order_id):

    order = order_service.get_buyer_order(
        order_id,
        current_user.id,
    )

    if order is None:
        abort(404)

    return render_template(
        "orders/buyer_detail.html",
        order=order,
        statuses=Order.STATUSES,
        is_late=order_service.is_order_late(order),
        conversation_messages=(
            order_service.get_conversation_messages(order)
        ),
        seller_review=(
            review_service.get_order_review(order.id)
        ),
        can_review=(
            review_service.can_review(order, current_user.id)
        ),
    )


# ==========================================
# BUYER CONFIRMS RECEIPT
# ==========================================

@buyer_orders_bp.route(
    "/<int:order_id>/confirm",
    methods=["POST"]
)
@role_required("buyer")
def confirm_received(order_id):

    order = order_service.get_buyer_order(
        order_id,
        current_user.id,
    )

    if order is None:
        abort(404)

    try:

        _, release_info = order_service.confirm_received(order)

    except ValueError as exc:

        db.session.rollback()
        flash(str(exc), "warning")

    except SQLAlchemyError:

        db.session.rollback()

        current_app.logger.exception(
            "Could not confirm receipt and release escrow."
        )

        flash(
            "Could not confirm delivery right now. Please try again.",
            "danger",
        )

    else:

        flash(
            f"Delivery confirmed! ৳{release_info['payout_amount']:.2f} "
            f"released to the seller "
            f"(৳{release_info['commission_amount']:.2f} platform commission).",
            "success",
        )

    return redirect(
        url_for(
            "buyer_orders.detail",
            order_id=order.id,
        )
    )


# ==========================================
# BUYER SENDS MESSAGE / REPORTS PROBLEM
# ==========================================

@buyer_orders_bp.route(
    "/<int:order_id>/problem",
    methods=["POST"]
)
@role_required("buyer")
def report_problem(order_id):

    order = order_service.get_buyer_order(
        order_id,
        current_user.id,
    )

    if order is None:
        abort(404)

    message = request.form.get(
        "problem_report",
        "",
    )

    try:

        order_service.report_problem(
            order,
            message,
        )

    except ValueError as exc:

        flash(str(exc), "warning")

    else:

        flash(
            "Your message was sent to the seller.",
            "success",
        )

    return redirect(
        url_for(
            "buyer_orders.detail",
            order_id=order.id,
        )
    )


# ==========================================
# SELLER RATING & REVIEW (SCRUM-42)
# ==========================================

@buyer_orders_bp.route(
    "/<int:order_id>/review",
    methods=["POST"]
)
@role_required("buyer")
def submit_review(order_id):

    order = order_service.get_buyer_order(
        order_id,
        current_user.id,
    )

    if order is None:
        abort(404)

    rating = request.form.get("rating")
    review = request.form.get("review", "")

    try:

        review_service.create_review(
            order=order,
            buyer_id=current_user.id,
            rating=rating,
            review=review,
        )

    except ValueError as exc:

        flash(str(exc), "warning")

    except SQLAlchemyError:

        db.session.rollback()

        current_app.logger.exception(
            "Could not save seller review."
        )

        flash(
            "Could not save your review. Please try again.",
            "danger",
        )

    else:

        flash(
            "Thank you! Your seller rating and review "
            "have been submitted successfully.",
            "success",
        )

    return redirect(
        url_for(
            "buyer_orders.detail",
            order_id=order_id,
        )
    )