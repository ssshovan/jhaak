"""Seller pages: My group deals, Start a group deal, Cancel a deal."""
from datetime import timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user

from app.extensions import db
from app.forms.deal_forms import DealForm
from app.models.deal import Deal
from app.models.product import Product
from app.services import deal_service
from app.utils.decorators import role_required
from app.utils.timezone import utc_now, utc_to_bd

seller_deals_bp = Blueprint("seller_deals", __name__, url_prefix="/seller/deals")


@seller_deals_bp.route("/")
@role_required("seller")
def index():
    deals = (Deal.query.join(Deal.product)
             .filter(Product.seller_id == current_user.id)
             .order_by(Deal.created_at.desc())
             .all())
    return render_template("seller_deals/index.html", deals=deals)


@seller_deals_bp.route("/new", methods=["GET", "POST"])
@role_required("seller")
def new():
    products = deal_service.eligible_products(current_user)
    if not products:
        flash("To start a group deal you need a live product with at least 2 in stock "
              "and no open deal.", "warning")
        return redirect(url_for("seller_deals.index"))

    form = DealForm()
    form.product_id.choices = [(0, "Choose a product")] + [(p.id, f"{p.name} · ৳{p.price:,.0f} · {p.stock} in stock")
                                                           for p in products]
    if request.method == "GET":
        form.product_id.data = request.args.get("product_id", 0, type=int)
        # suggest a deadline 3 days from now (Bangladesh time) so the field isn't empty
        form.deadline.data = utc_to_bd(utc_now() + timedelta(days=3)).replace(
            tzinfo=None, minute=0, second=0, microsecond=0)

    if form.validate_on_submit():
        product = next((p for p in products if p.id == form.product_id.data), None)
        if product is None:
            form.product_id.errors.append("Choose one of your products.")
        else:
            errors = deal_service.check_deal(product, form)
            for field_name, message in errors.items():
                getattr(form, field_name).errors.append(message)
            if not errors:
                deal_service.create_deal(product, form)
                flash(f"Group deal started for “{product.name}”.", "success")
                return redirect(url_for("seller_deals.index"))

    # price and stock of each product, for the live preview on the page
    product_info = {p.id: {"name": p.name, "price": float(p.price), "stock": p.stock,
                           "image": p.cover_image} for p in products}
    return render_template("seller_deals/form.html", form=form, product_info=product_info,
                           max_tiers=deal_service.MAX_TIERS)


@seller_deals_bp.route("/<int:deal_id>/cancel", methods=["POST"])
@role_required("seller")
def cancel(deal_id):
    deal = db.session.get(Deal, deal_id)
    # a seller can only cancel their own deals; anything else looks like 404
    if deal is None or deal.product.seller_id != current_user.id:
        abort(404)
    if not deal_service.can_cancel(deal):
        flash("This deal can't be cancelled: buyers have already joined, or it is no longer open.", "danger")
        return redirect(url_for("seller_deals.index"))
    deal_service.cancel_deal(deal)
    flash(f"The group deal for “{deal.product.name}” was cancelled.", "info")
    return redirect(url_for("seller_deals.index"))
