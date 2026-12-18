"""Buyer pages: browse open group deals, and the deal page (progress, countdown, tiers)."""
from flask import Blueprint, abort, render_template, request
from flask_login import current_user

from app.extensions import db
from app.models.deal import Deal
from app.services import deal_service, delivery_service, review_service

deals_bp = Blueprint("deals", __name__, url_prefix="/deals")


@deals_bp.route("/")
def index():
    sort = request.args.get("sort", "ending_soon")
    if sort not in deal_service.DEAL_SORTS:
        sort = "ending_soon"
    deals = deal_service.open_deals(sort)
    return render_template("deals/index.html", deals=deals, sort=sort, sorts=deal_service.DEAL_SORTS)


@deals_bp.route("/<int:deal_id>")
def detail(deal_id):
    deal = db.session.get(Deal, deal_id)
    if deal is None:
        abort(404)
    is_owner = current_user.is_authenticated and current_user.id == deal.product.seller_id
    if deal.product.is_draft and not is_owner:
        abort(404)

    delivery_selection = None
    if current_user.is_authenticated and current_user.role == "buyer":
        delivery_selection = delivery_service.get_selection(current_user.id)

    return render_template(
        "deals/detail.html",
        deal=deal,
        product=deal.product,
        is_owner=is_owner,
        joined=deal_service.has_joined(deal, current_user),
        delivery_selection=delivery_selection,
        seller_rating=review_service.get_seller_rating(
            deal.product.seller_id
        ),
    )