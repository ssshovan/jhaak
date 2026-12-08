"""Business logic for products: create, update, delete, tags."""
import re

from app.extensions import db
from app.models.product import Category, Product, ProductImage
from app.services import image_service

MAX_TAGS = 10
MAX_TAG_LENGTH = 30


def category_choices():
    """(id, name) pairs for the Category dropdown."""
    return [(c.id, c.name) for c in Category.query.order_by(Category.id).all()]


def normalize_tags(raw):
    """
    "Camera, Fast Charging,camera , 5G!" -> "camera,fast-charging,5g"
    lowercase, spaces -> dashes, only letters/numbers/dashes, no duplicates.
    """
    tags = []
    for part in (raw or "").split(","):
        tag = re.sub(r"\s+", "-", part.strip().lower())
        tag = re.sub(r"[^a-z0-9\-]", "", tag).strip("-")
        if tag and tag not in tags:
            tags.append(tag[:MAX_TAG_LENGTH])
    return ",".join(tags[:MAX_TAGS])


def _fill_from_form(product, form):
    product.name = form.name.data.strip()
    product.category_id = form.category_id.data
    product.price = form.price.data
    product.stock = form.stock.data
    product.description = (form.description.data or "").strip() or None
    product.tags = normalize_tags(form.tags.data)


def _add_images(product, files):
    start = len(product.images)
    for i, file in enumerate(files):
        url = image_service.save_product_image(file)
        product.images.append(ProductImage(url=url, position=start + i))


def create_product(seller, form, files, status="active"):
    product = Product(seller_id=seller.id, status=status)
    _fill_from_form(product, form)
    _add_images(product, files)
    db.session.add(product)
    db.session.commit()
    return product


def update_product(product, form, files, remove_image_ids, status="active"):
    _fill_from_form(product, form)
    product.status = status

    # remove the images the seller ticked, then renumber the rest
    for image in list(product.images):
        if image.id in remove_image_ids:
            image_service.delete_product_image(image.url)
            product.images.remove(image)      # delete-orphan removes the row
    for position, image in enumerate(product.images):
        image.position = position

    _add_images(product, files)
    db.session.commit()
    return product


def has_deal_buyers(product):
    """True when buyers have joined (and paid for) a group deal on this product."""
    return any(deal.participants for deal in product.deals)


def delete_product(product):
    # group deals nobody joined are removed with the product (their tiers go with them)
    for deal in product.deals:
        db.session.delete(deal)
    for image in product.images:
        image_service.delete_product_image(image.url)
    db.session.delete(product)
    db.session.commit()
