"""Seller pages: My products, Add product, Edit product, Delete product."""
from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user

from app.extensions import db
from app.forms.product_forms import ProductForm
from app.models.product import Product
from app.services import gemini_service, product_service, review_service
from app.services.image_service import MAX_IMAGES_PER_PRODUCT
from app.utils.decorators import role_required

seller_products_bp = Blueprint("seller_products", __name__, url_prefix="/seller/products")


def _get_own_product(product_id):
    """A seller can only touch their own products; anything else looks like 404."""
    product = db.session.get(Product, product_id)
    if product is None or product.seller_id != current_user.id:
        abort(404)
    return product


@seller_products_bp.route("/")
@role_required("seller")
def index():
    status = request.args.get("status", "all")
    query = current_user.products
    if status in Product.STATUSES:
        query = query.filter_by(status=status)
    products = query.order_by(Product.updated_at.desc()).all()

    counts = {
        "all": current_user.products.count(),
        "active": current_user.products.filter_by(status="active").count(),
        "draft": current_user.products.filter_by(status="draft").count(),
        "out_of_stock": current_user.products.filter(Product.stock == 0).count(),
    }
    return render_template(
        "seller_products/index.html",
        products=products,
        counts=counts,
        status=status,
        seller_review_name=current_user.name,
        seller_review_overview=review_service.get_seller_review_overview(
            current_user.id
        ),
    )


@seller_products_bp.route("/new", methods=["GET", "POST"])
@role_required("seller")
def new():
    form = ProductForm()
    form.category_id.choices = [(0, "Choose a category")] + product_service.category_choices()

    if form.validate_on_submit():
        files = form.uploaded_files()
        if len(files) > MAX_IMAGES_PER_PRODUCT:
            form.images.errors.append(f"You can upload at most {MAX_IMAGES_PER_PRODUCT} images.")
        else:
            status = "draft" if form.save_draft.data else "active"
            product = product_service.create_product(current_user, form, files, status)
            if status == "draft":
                flash(f"“{product.name}” saved as a draft. Buyers can't see it yet.", "info")
            else:
                flash(f"“{product.name}” is now live in the catalog.", "success")
            return redirect(url_for("seller_products.index"))

    return render_template("seller_products/form.html", form=form, product=None,
                           max_images=MAX_IMAGES_PER_PRODUCT)


@seller_products_bp.route("/<int:product_id>/edit", methods=["GET", "POST"])
@role_required("seller")
def edit(product_id):
    product = _get_own_product(product_id)
    form = ProductForm(obj=product)          # obj= pre-fills the fields from the product
    form.category_id.choices = [(0, "Choose a category")] + product_service.category_choices()
    if request.method == "GET":
        form.tags.data = ", ".join(product.tag_list)

    if form.validate_on_submit():
        files = form.uploaded_files()
        remove_ids = request.form.getlist("remove_images", type=int)
        remaining = len([img for img in product.images if img.id not in remove_ids])
        if remaining + len(files) > MAX_IMAGES_PER_PRODUCT:
            form.images.errors.append(
                f"A product can have at most {MAX_IMAGES_PER_PRODUCT} images "
                f"({remaining} kept + {len(files)} new)."
            )
        else:
            status = "draft" if form.save_draft.data else "active"
            product_service.update_product(product, form, files, remove_ids, status)
            flash(f"“{product.name}” updated.", "success")
            return redirect(url_for("seller_products.index"))

    return render_template("seller_products/form.html", form=form, product=product,
                           max_images=MAX_IMAGES_PER_PRODUCT)


@seller_products_bp.route("/<int:product_id>/delete", methods=["POST"])
@role_required("seller")
def delete(product_id):
    product = _get_own_product(product_id)
    name = product.name
    if product_service.has_deal_buyers(product):
        flash(f"“{name}” can't be deleted because buyers joined a group deal for it.", "danger")
        return redirect(url_for("seller_products.index"))
    product_service.delete_product(product)
    flash(f"“{name}” was deleted.", "info")
    return redirect(url_for("seller_products.index"))


@seller_products_bp.route("/ai-draft", methods=["POST"])
@role_required("seller")
def ai_draft():
    """
    Called by the Add/Edit product page (JavaScript) when the seller clicks "Generate with AI".
    Gets JSON {name, category_id, specs} and answers JSON {ok, description, tags} or {ok: false, error}.
    Nothing is saved here: the draft only fills the form, the seller reviews it, then saves as usual.
    """
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()[:150]
    specs = str(data.get("specs", "")).strip()[:1500]
    if not name or not specs:
        return jsonify(ok=False, error="Enter the product name and a few key specifications first."), 400

    categories = dict(product_service.category_choices())
    category = categories.get(int(data.get("category_id") or 0), "")
    draft, error = gemini_service.write_product(name, category, specs, gemini_service.known_tags())
    if error:
        return jsonify(ok=False, error=error), 503

    tags = [t for t in product_service.normalize_tags(", ".join(draft["tags"])).split(",") if t]
    return jsonify(ok=True, description=draft["description"], tags=tags)

