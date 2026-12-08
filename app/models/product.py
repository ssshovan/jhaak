"""categories, products and product_images tables."""
from datetime import datetime

from app.extensions import db


class Category(db.Model):
    __tablename__ = "categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), unique=True, nullable=False)
    slug = db.Column(db.String(60), unique=True, nullable=False)

    products = db.relationship("Product", back_populates="category")

    def __repr__(self):
        return f"<Category {self.name}>"


class Product(db.Model):
    __tablename__ = "products"

    STATUSES = ("active", "draft")   # draft = saved but hidden from the catalog

    id = db.Column(db.Integer, primary_key=True)
    seller_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=False, index=True)
    name = db.Column(db.String(150), nullable=False)
    description = db.Column(db.Text)
    price = db.Column(db.Numeric(10, 2), nullable=False)
    stock = db.Column(db.Integer, nullable=False, default=0)
    # search tags, stored lowercase and comma-separated: "camera,battery,gaming"
    tags = db.Column(db.String(255), nullable=False, default="")
    status = db.Column(db.String(10), nullable=False, default="active", index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    seller = db.relationship("User", backref=db.backref("products", lazy="dynamic"))
    category = db.relationship("Category", back_populates="products")
    images = db.relationship(
        "ProductImage",
        back_populates="product",
        order_by="ProductImage.position",
        cascade="all, delete-orphan",   # deleting a product deletes its image rows
    )

    # --- helpers used by templates ---
    @property
    def tag_list(self):
        return [t for t in (self.tags or "").split(",") if t]

    @property
    def cover_image(self):
        return self.images[0].url if self.images else None

    @property
    def in_stock(self):
        return self.stock > 0

    @property
    def open_deal(self):
        """The group deal buyers can join right now (open and before its deadline), or None."""
        from app.models.deal import Deal          # imported here to avoid a circular import
        from app.utils.timezone import utc_now
        return (self.deals
                .filter(Deal.status == "open", Deal.deadline > utc_now())
                .order_by(Deal.deadline)
                .first())

    @property
    def is_draft(self):
        return self.status == "draft"

    def __repr__(self):
        return f"<Product {self.name}>"


class ProductImage(db.Model):
    __tablename__ = "product_images"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(
        db.Integer, db.ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    url = db.Column(db.String(500), nullable=False)   # /static/uploads/... locally, Cloudinary URL online
    position = db.Column(db.Integer, nullable=False, default=0)

    product = db.relationship("Product", back_populates="images")
