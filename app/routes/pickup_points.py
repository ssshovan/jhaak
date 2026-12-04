"""Admin routes for pickup point management."""

from flask import (
    Blueprint, abort, flash, jsonify, redirect,
    render_template, request, url_for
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


@pickup_points_bp.route("/search")
@role_required("admin")
def search():
    query = request.args.get("q", "").strip()

    if len(query) < 3 or len(query) > 200:
        return jsonify({
            "results": [],
            "error": "Enter an address between 3 and 200 characters."
        }), 400

    try:
        results = pickup_service.search_addresses(query)
    except pickup_service.GeocodingUnavailable:
        return jsonify({
            "results": [],
            "error": "Address search is temporarily unavailable. Please try again."
        }), 502

    return jsonify({"results": results})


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