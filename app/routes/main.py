"""Public pages (home)."""
from flask import Blueprint, render_template

from app.models.product import Product

main_bp = Blueprint("main", __name__)


@main_bp.route("/")
def index():
    latest = (Product.query.filter_by(status="active")
              .order_by(Product.created_at.desc())
              .limit(4).all())
    return render_template("main/index.html", latest=latest)
