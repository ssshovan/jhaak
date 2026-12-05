"""Buyer delivery selection pages."""

from flask import (
    Blueprint, flash, redirect,
    render_template, request, url_for
)

from flask_login import current_user

from app.forms.delivery_forms import DeliveryForm
from app.services import delivery_service
from app.utils.decorators import role_required


delivery_bp = Blueprint(
    "delivery",
    __name__,
    url_prefix="/buyer/delivery"
)


@delivery_bp.route("/", methods=["GET", "POST"])
@role_required("buyer")
def index():

    points = delivery_service.get_active_points()
    selection = delivery_service.get_selection(
        current_user.id
    )

    rates = delivery_service.get_rates()

    form = DeliveryForm()

    form.pickup_point_id.choices = [
        (0, "Choose a pickup point")
    ] + [
        (point.id, point.address)
        for point in points
    ]

    active_ids = {point.id for point in points}

    if request.method == "GET" and selection:

        form.delivery_method.data = (
            selection.delivery_method
        )

        form.pickup_point_id.data = (
            selection.pickup_point_id
            if selection.pickup_point_id in active_ids
            else 0
        )

        form.region.data = selection.region or ""

        form.address.data = (
            selection.address
            if selection.delivery_method == "home"
            else ""
        )

    if form.validate_on_submit():

        try:
            delivery_service.save_selection(
                current_user.id,
                form
            )

        except ValueError as error:
            flash(str(error), "danger")

        else:
            flash(
                "Delivery option saved successfully.",
                "success"
            )

            return redirect(
                url_for("delivery.index")
            )

    return render_template(
        "delivery/index.html",
        form=form,
        selection=selection,
        rates=rates,
        active_ids=active_ids
    )