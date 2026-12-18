"""Buyer catalog: AI search, keyword search + filters, and the product detail page."""
from flask import Blueprint, abort, redirect, render_template, request, url_for
from flask_login import current_user

from app.extensions import db
from app.models.product import Category, Product
from app.services import catalog_service as cs
from app.services import gemini_service, review_service

catalog_bp = Blueprint("catalog", __name__, url_prefix="/catalog")

# example questions under the "Ask Jhaak AI" box (Figma AI-01)
AI_EXAMPLES = ["phone under 30k with good camera", "wireless earbuds under 3000", "fitness watch with gps"]


@catalog_bp.route("/")
def index():
    # 1. read the filters from the URL
    filters, errors = cs.read_filters(request.args)
    page = max(request.args.get("page", 1, type=int), 1)

    # AI search info (set by ai_search below), kept on every chip and page link
    ai = {key: request.args[key] for key in ("ai_q", "ai_by", "ai_error") if request.args.get(key)}

    # 2. search
    results = cs.search(filters, page)

    # 3. chips for the active filters, and suggestions when nothing matches
    categories = Category.query.order_by(Category.id).all()
    category_names = {c.slug: c.name for c in categories}
    chips = [(label, {**cs.filters_to_args(smaller), **ai})
             for label, smaller in cs.filter_chips(filters, category_names)]
    suggestions = []
    if results.total == 0 and cs.has_filters(filters):
        suggestions = [(label, {**cs.filters_to_args(smaller), **ai}, count)
                       for label, smaller, count in cs.relax_suggestions(filters, category_names)]

    return render_template(
        "catalog/index.html",
        filters=filters,
        args={**cs.filters_to_args(filters), **ai},   # current filters, used by the price boxes and page links
        errors=errors,
        has_filters=cs.has_filters(filters),
        results=results,
        categories=categories,
        chips=chips,
        suggestions=suggestions,
        sorts=cs.SORTS,
        ai=ai,
        ai_examples=AI_EXAMPLES,
        ai_ready=gemini_service.is_configured(),
    )


@catalog_bp.route("/ai")
def ai_search():
    """
    "Ask Jhaak AI": Gemini turns the sentence into filters, then we show the normal
    catalog page with those filters (so chips, sorting and pages all just work).
    """
    query = " ".join(request.args.get("q", "").split())[:200]
    if not query:
        return redirect(url_for("catalog.index"))

    args, used_ai, error = gemini_service.interpret(query)
    args["ai_q"] = query
    args["ai_by"] = "gemini" if used_ai else "keywords"
    if error:
        args["ai_error"] = error
    return redirect(url_for("catalog.index", **args))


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
    return render_template(
        "catalog/detail.html",
        product=product,
        related=related,
        is_owner=is_owner,
        seller_review_name=product.seller.name,
        seller_review_overview=review_service.get_seller_review_overview(
            product.seller_id
        ),
    )
