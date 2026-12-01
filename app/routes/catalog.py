"""Buyer catalog: search + filters, and the product detail page."""
from flask import Blueprint, abort, render_template, request
from flask_login import current_user

from app.extensions import db
from app.models.product import Category, Product
from app.services import catalog_service
from app.services.catalog_service import SORTS, CatalogFilters

catalog_bp = Blueprint("catalog", __name__, url_prefix="/catalog")


@catalog_bp.route("/")
def index():
    filters = CatalogFilters.from_args(request.args)
    results = catalog_service.search(filters)

    categories = Category.query.order_by(Category.id).all()
    category_names = {c.slug: c.name for c in categories}
    suggestions = []
    if results.total == 0 and filters.has_filters:
        suggestions = catalog_service.relax_suggestions(filters, category_names)

    return render_template(
        "catalog/index.html",
        filters=filters,
        results=results,
        categories=categories,
        chips=filters.chips(category_names),
        suggestions=suggestions,
        sorts=SORTS,
    )


@catalog_bp.route("/<int:product_id>")
def detail(product_id):
    product = db.session.get(Product, product_id)
    if product is None:
        abort(404)
    is_owner = current_user.is_authenticated and current_user.id == product.seller_id
    if product.is_draft and not is_owner:
        abort(404)          # drafts are only visible to the seller who owns them

    related = (Product.query
               .filter(Product.category_id == product.category_id,
                       Product.id != product.id,
                       Product.status == "active")
               .order_by(Product.created_at.desc())
               .limit(4).all())
    return render_template("catalog/detail.html", product=product, related=related, is_owner=is_owner)
