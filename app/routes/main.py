"""Public pages (home)."""
from flask import Blueprint, render_template

from app.models.product import Product
from app.services import deal_service

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    latest = (Product.query.filter_by(status="active")
              .order_by(Product.created_at.desc())
              .limit(4).all())
    ending_soon = deal_service.open_deals("ending_soon", limit=4)
    return render_template("main/index.html", latest=latest, ending_soon=ending_soon)
