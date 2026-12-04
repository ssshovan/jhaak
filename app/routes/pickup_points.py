from flask import (
    Blueprint, abort, flash,
    redirect, render_template, url_for
)

from app.extensions import db
from app.forms.pickup_forms import PickupPointForm
from app.models.pickup_point import PickupPoint
from app.services import pickup_service
from app.utils.decorators import role_required


pickup_points_bp = Blueprint(
    "pickup_points",
    __name__,
    url_prefix="/admin/pickup-points"
)


def get_point_or_404(point_id):
    point = db.session.get(PickupPoint, point_id)

    if point is None:
        abort(404)

    return point


@pickup_points_bp.route("/")
@role_required("admin")
def index():
    points = pickup_service.get_all_points()

    return render_template(
        "pickup_points/index.html",
        points=points
    )


@pickup_points_bp.route("/new", methods=["GET", "POST"])
@role_required("admin")
def new():
    form = PickupPointForm()

    if form.validate_on_submit():
        pickup_service.create_point(form)

        flash("Pickup point added successfully.", "success")

        return redirect(url_for("pickup_points.index"))

    return render_template(
        "pickup_points/form.html",
        form=form,
        title="Add pickup point"
    )


@pickup_points_bp.route(
    "/<int:point_id>/edit",
    methods=["GET", "POST"]
)
@role_required("admin")
def edit(point_id):
    point = get_point_or_404(point_id)
    form = PickupPointForm(obj=point)

    if form.validate_on_submit():
        pickup_service.update_point(point, form)

        flash("Pickup point updated successfully.", "success")

        return redirect(url_for("pickup_points.index"))

    return render_template(
        "pickup_points/form.html",
        form=form,
        title="Edit pickup point"
    )


@pickup_points_bp.route(
    "/<int:point_id>/delete",
    methods=["POST"]
)
@role_required("admin")
def delete(point_id):
    point = get_point_or_404(point_id)

    pickup_service.delete_point(point)

    flash("Pickup point deleted successfully.", "success")

    return redirect(url_for("pickup_points.index"))