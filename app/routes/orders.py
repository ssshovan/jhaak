"""Seller order management routes."""

from datetime import date

from flask import (
    Blueprint,
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from flask_login import current_user

from app.services import order_service
from app.utils.decorators import role_required


orders_bp = Blueprint(
    "orders",
    __name__,
    url_prefix="/seller/orders",
)


# ==========================================
# SELLER ORDER LIST
# ==========================================

@orders_bp.route("/", methods=["GET"])
@role_required("seller")
def seller_index():

    orders = order_service.get_seller_orders(current_user.id)

    late_order_ids = {
        order.id
        for order in orders
        if order_service.is_order_late(order)
    }

    return render_template(
        "orders/seller_index.html",
        orders=orders,
        late_order_ids=late_order_ids,
    )


# ==========================================
# SELLER ORDER DETAILS
# ==========================================

@orders_bp.route("/<int:order_id>", methods=["GET"])
@role_required("seller")
def seller_detail(order_id):

    order = order_service.get_seller_order(
        order_id,
        current_user.id
    )

    if order is None:
        abort(404)

    return render_template(
        "orders/seller_detail.html",
        order=order,
        next_status=order_service.get_next_status(order.status),
        is_late=order_service.is_order_late(order),
        now_date=date.today().isoformat(),
        conversation_messages=order_service.get_conversation_messages(order),
    )


# ==========================================
# SET EXPECTED DELIVERY DATE
# ==========================================

@orders_bp.route("/<int:order_id>/delivery-date", methods=["POST"])
@role_required("seller")
def set_delivery_date(order_id):

    order = order_service.get_seller_order(
        order_id,
        current_user.id
    )

    if order is None:
        abort(404)

    raw_date = request.form.get(
        "expected_delivery_date",
        ""
    ).strip()

    if not raw_date:

        flash(
            "Please select an expected delivery date.",
            "warning"
        )

        return redirect(
            url_for(
                "orders.seller_detail",
                order_id=order.id
            )
        )

    try:

        expected_date = date.fromisoformat(raw_date)

        order_service.set_expected_delivery_date(
            order,
            expected_date
        )

    except ValueError as exc:

        flash(str(exc), "danger")

    else:

        flash(
            "Expected delivery date updated successfully.",
            "success"
        )

    return redirect(
        url_for(
            "orders.seller_detail",
            order_id=order.id
        )
    )


# ==========================================
# UPDATE ORDER STATUS
# ==========================================

@orders_bp.route("/<int:order_id>/status", methods=["POST"])
@role_required("seller")
def update_order_status(order_id):

    order = order_service.get_seller_order(
        order_id,
        current_user.id
    )

    if order is None:
        abort(404)

    new_status = request.form.get(
        "status",
        ""
    ).strip()

    try:

        order_service.update_status(
            order,
            new_status
        )

    except ValueError as exc:

        flash(str(exc), "danger")

    else:

        flash(
            f"Order status updated to {order.status}.",
            "success"
        )

    return redirect(
        url_for(
            "orders.seller_detail",
            order_id=order.id
        )
    )


# ==========================================
# SELLER SENDS MESSAGE TO BUYER
# ==========================================

@orders_bp.route(
    "/<int:order_id>/conversation",
    methods=["POST"]
)
@role_required("seller")
def send_conversation_message(order_id):

    order = order_service.get_seller_order(
        order_id,
        current_user.id
    )

    if order is None:
        abort(404)

    message = request.form.get(
        "message",
        ""
    )

    try:

        order_service.send_conversation_message(
            order,
            current_user,
            message
        )

    except ValueError as exc:

        flash(str(exc), "warning")

    else:

        flash(
            "Your reply was sent to the buyer.",
            "success"
        )

    return redirect(
        url_for(
            "orders.seller_detail",
            order_id=order.id
        )
    )


# ==========================================
# SELLER CLOSES CONVERSATION
# ==========================================

@orders_bp.route(
    "/<int:order_id>/conversation/close",
    methods=["POST"]
)
@role_required("seller")
def close_conversation(order_id):

    order = order_service.get_seller_order(
        order_id,
        current_user.id
    )

    if order is None:
        abort(404)

    try:

        order_service.close_conversation(
            order,
            current_user
        )

    except ValueError as exc:

        flash(str(exc), "warning")

    else:

        flash(
            "Conversation closed successfully.",
            "success"
        )

    return redirect(
        url_for(
            "orders.seller_detail",
            order_id=order.id
        )
    )