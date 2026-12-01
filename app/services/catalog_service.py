"""
Catalog search for buyers: keyword + category + price range + in stock,
sorting and pagination. Results always come from the products table.

All filters live in the URL (?q=phone&category=phones&max_price=20000),
so a search can be bookmarked or shared.
"""
from copy import deepcopy
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from sqlalchemy import or_
from sqlalchemy.orm import contains_eager, joinedload, selectinload

from app.models.product import Category, Product

PER_PAGE = 12

# key in the URL -> (label shown in the Sort dropdown, ORDER BY)
SORTS = {
    "newest": ("Newest", Product.created_at.desc()),
    "price_asc": ("Price: low to high", Product.price.asc()),
    "price_desc": ("Price: high to low", Product.price.desc()),
    "name": ("Name A–Z", Product.name.asc()),
}


def _parse_price(raw, label, errors):
    if raw in (None, ""):
        return None
    try:
        value = Decimal(str(raw).replace(",", ""))
    except InvalidOperation:
        errors.append(f"{label} must be a number, so it was ignored.")
        return None
    if value < 0:
        errors.append(f"{label} can't be negative, so it was ignored.")
        return None
    return value


def _money(value):
    return f"৳{value:,.0f}"


def _plain(value):
    """Decimal -> short text for the URL: 1000 -> "1000", 1000.50 -> "1000.5"."""
    return format(value.normalize(), "f")


@dataclass
class CatalogFilters:
    q: str = ""
    categories: list = field(default_factory=list)   # category slugs, e.g. ["phones", "wearables"]
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    in_stock: bool = False
    sort: str = "newest"
    page: int = 1
    errors: list = field(default_factory=list)       # friendly messages for bad input

    @classmethod
    def from_args(cls, args):
        """Read the filters from request.args (the URL query string)."""
        f = cls()
        f.q = " ".join(args.get("q", "").split())[:100]
        f.categories = [slug for slug in args.getlist("category") if slug]
        f.min_price = _parse_price(args.get("min_price"), "Min price", f.errors)
        f.max_price = _parse_price(args.get("max_price"), "Max price", f.errors)
        if f.min_price is not None and f.max_price is not None and f.min_price > f.max_price:
            f.min_price, f.max_price = f.max_price, f.min_price
            f.errors.append("Min price was higher than max price, so they were swapped.")
        f.in_stock = args.get("in_stock") == "1"
        f.sort = args.get("sort") if args.get("sort") in SORTS else "newest"
        f.page = max(args.get("page", 1, type=int) or 1, 1)
        return f

    def to_args(self):
        """The opposite of from_args: a dict for url_for(), without empty values."""
        args = {}
        if self.q:
            args["q"] = self.q
        if self.categories:
            args["category"] = self.categories
        if self.min_price is not None:
            args["min_price"] = _plain(self.min_price)
        if self.max_price is not None:
            args["max_price"] = _plain(self.max_price)
        if self.in_stock:
            args["in_stock"] = "1"
        if self.sort != "newest":
            args["sort"] = self.sort
        return args

    def without(self, name, value=None):
        """A copy with one filter removed (page reset to 1)."""
        f = deepcopy(self)
        f.page, f.errors = 1, []
        if name == "category":
            f.categories = [c for c in f.categories if c != value]
        elif name == "in_stock":
            f.in_stock = False
        else:
            setattr(f, name, "" if name == "q" else None)
        return f

    @property
    def has_filters(self):
        return bool(self.q or self.categories or self.min_price is not None
                    or self.max_price is not None or self.in_stock)

    def chips(self, category_names):
        """Removable chips for the active filters: [(label, filters_without_it), ...]."""
        chips = []
        if self.q:
            chips.append((f"“{self.q}”", self.without("q")))
        for slug in self.categories:
            chips.append((f"Category: {category_names.get(slug, slug)}", self.without("category", slug)))
        if self.min_price is not None:
            chips.append((f"Min price: {_money(self.min_price)}", self.without("min_price")))
        if self.max_price is not None:
            chips.append((f"Max price: {_money(self.max_price)}", self.without("max_price")))
        if self.in_stock:
            chips.append(("In stock only", self.without("in_stock")))
        return chips


def _like(word):
    """%word% for SQL LIKE, with % and _ typed by the user treated as normal characters."""
    escaped = word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def build_query(f):
    """Only live (active) products. Every keyword must match name, description, tags or category."""
    query = (Product.query
             .join(Product.category)
             .filter(Product.status == "active"))

    for word in f.q.split()[:6]:
        pattern = _like(word)
        query = query.filter(or_(
            Product.name.ilike(pattern, escape="\\"),
            Product.description.ilike(pattern, escape="\\"),
            Product.tags.ilike(pattern, escape="\\"),
            Category.name.ilike(pattern, escape="\\"),
        ))
    if f.categories:
        query = query.filter(Category.slug.in_(f.categories))
    if f.min_price is not None:
        query = query.filter(Product.price >= f.min_price)
    if f.max_price is not None:
        query = query.filter(Product.price <= f.max_price)
    if f.in_stock:
        query = query.filter(Product.stock > 0)
    return query


def search(f):
    """One page of results (Flask-SQLAlchemy Pagination object)."""
    query = (build_query(f)
             .options(contains_eager(Product.category), joinedload(Product.seller), selectinload(Product.images))
             .order_by(SORTS[f.sort][1], Product.id.desc()))
    return query.paginate(page=f.page, per_page=PER_PAGE, error_out=False)


def relax_suggestions(f, category_names):
    """
    When nothing matches, suggest removing one filter and say how many products
    that would show (like the "loosen one filter" row in the Figma design).
    """
    suggestions = []
    for label, loosened in f.chips(category_names):
        count = build_query(loosened).count()
        if count:
            suggestions.append((f"Remove {label}", loosened, count))
    return suggestions
