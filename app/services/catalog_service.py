"""
Catalog search for buyers: keyword + category + price range + in stock,
sorting and pagination. Results always come from the products table.

The filters are kept in a normal dictionary, for example:
    {"q": "phone", "category": ["phones"], "min_price": None,
     "max_price": Decimal("20000"), "in_stock": False, "sort": "newest"}
They also live in the URL (?q=phone&category=phones&max_price=20000),
so a search can be bookmarked or shared.
"""
from decimal import Decimal, InvalidOperation

from sqlalchemy import func, or_

from app.models.deal import Deal
from app.models.product import Category, Product
from app.utils.timezone import utc_now

PER_PAGE = 12

# key in the URL -> (label shown in the Sort dropdown, ORDER BY)
SORTS = {
    "newest": ("Newest", Product.created_at.desc()),
    "price_asc": ("Price: low to high", Product.price.asc()),
    "price_desc": ("Price: high to low", Product.price.desc()),
    "name": ("Name A–Z", Product.name.asc()),
}


# ---------- 1. read the filters from the URL ----------

def parse_price(raw, label, errors):
    """'20,000' -> Decimal('20000'). Bad input is ignored and a message is added to errors."""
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


def read_filters(args):
    """Turn request.args into a filters dictionary. Returns (filters, errors)."""
    errors = []
    filters = {
        "q": " ".join(args.get("q", "").split())[:100],
        "category": [slug for slug in args.getlist("category") if slug],
        "tag": [tag for tag in args.getlist("tag") if tag],          # search tags, e.g. ["camera"]
        "min_price": parse_price(args.get("min_price"), "Min price", errors),
        "max_price": parse_price(args.get("max_price"), "Max price", errors),
        "in_stock": args.get("in_stock") == "1",
        "deals_only": args.get("deals_only") == "1",
        "sort": args.get("sort") if args.get("sort") in SORTS else "newest",
    }
    low, high = filters["min_price"], filters["max_price"]
    if low is not None and high is not None and low > high:
        filters["min_price"], filters["max_price"] = high, low
        errors.append("Min price was higher than max price, so they were swapped.")
    return filters, errors


def has_filters(filters):
    return bool(filters["q"] or filters["category"] or filters["tag"] or filters["min_price"] is not None
                or filters["max_price"] is not None or filters["in_stock"] or filters["deals_only"])


# ---------- 2. write the filters back into a URL ----------

def price_text(value):
    """Decimal -> short text for the URL: 1000 -> "1000", 1000.50 -> "1000.5"."""
    return format(value.normalize(), "f")


def filters_to_args(filters):
    """The filters as a dict for url_for(), leaving out the empty ones."""
    args = {}
    if filters["q"]:
        args["q"] = filters["q"]
    if filters["category"]:
        args["category"] = filters["category"]
    if filters["tag"]:
        args["tag"] = filters["tag"]
    if filters["min_price"] is not None:
        args["min_price"] = price_text(filters["min_price"])
    if filters["max_price"] is not None:
        args["max_price"] = price_text(filters["max_price"])
    if filters["in_stock"]:
        args["in_stock"] = "1"
    if filters["deals_only"]:
        args["deals_only"] = "1"
    if filters["sort"] != "newest":
        args["sort"] = filters["sort"]
    return args


def remove_filter(filters, name, value=None):
    """A new filters dictionary with one filter taken out (the original is not changed)."""
    smaller = dict(filters)
    if name == "category":
        smaller["category"] = [slug for slug in filters["category"] if slug != value]
    elif name == "tag":
        smaller["tag"] = [tag for tag in filters["tag"] if tag != value]
    elif name == "q":
        smaller["q"] = ""
    elif name in ("in_stock", "deals_only"):
        smaller[name] = False
    else:                                   # min_price or max_price
        smaller[name] = None
    return smaller


def filter_chips(filters, category_names):
    """One removable chip per active filter: [(label, filters_without_it), ...]."""
    chips = []
    if filters["q"]:
        chips.append((f"“{filters['q']}”", remove_filter(filters, "q")))
    for slug in filters["category"]:
        chips.append((f"Category: {category_names.get(slug, slug)}", remove_filter(filters, "category", slug)))
    for tag in filters["tag"]:
        chips.append((f"Tag: {tag}", remove_filter(filters, "tag", tag)))
    if filters["min_price"] is not None:
        chips.append((f"Min price: ৳{filters['min_price']:,.0f}", remove_filter(filters, "min_price")))
    if filters["max_price"] is not None:
        chips.append((f"Max price: ৳{filters['max_price']:,.0f}", remove_filter(filters, "max_price")))
    if filters["in_stock"]:
        chips.append(("In stock only", remove_filter(filters, "in_stock")))
    if filters["deals_only"]:
        chips.append(("Group deals only", remove_filter(filters, "deals_only")))
    return chips


# ---------- 3. search the database ----------

def build_query(filters):
    """Only live (active) products. Every keyword must match name, description, tags or category."""
    query = Product.query.join(Product.category).filter(Product.status == "active")

    for word in filters["q"].split()[:6]:
        pattern = f"%{word}%"
        query = query.filter(or_(
            Product.name.ilike(pattern),
            Product.description.ilike(pattern),
            Product.tags.ilike(pattern),
            Category.name.ilike(pattern),
        ))
    if filters["category"]:
        query = query.filter(Category.slug.in_(filters["category"]))
    for tag in filters["tag"]:
        # tags are stored like "camera,battery": wrap in commas so "cam" doesn't match "camera"
        query = query.filter(func.concat(",", Product.tags, ",").like(f"%,{tag},%"))
    if filters["min_price"] is not None:
        query = query.filter(Product.price >= filters["min_price"])
    if filters["max_price"] is not None:
        query = query.filter(Product.price <= filters["max_price"])
    if filters["in_stock"]:
        query = query.filter(Product.stock > 0)
    if filters["deals_only"]:
        # products that have at least one open group deal that hasn't ended
        query = query.filter(Product.deals.any((Deal.status == "open") & (Deal.deadline > utc_now())))
    return query


def search(filters, page=1):
    """One page of results (a Flask-SQLAlchemy Pagination object)."""
    order_by = SORTS[filters["sort"]][1]
    query = build_query(filters).order_by(order_by, Product.id.desc())
    return query.paginate(page=page, per_page=PER_PAGE, error_out=False)


def relax_suggestions(filters, category_names):
    """
    When nothing matches, suggest removing one filter and say how many products
    that would show (like the "loosen one filter" row in the Figma design).
    """
    suggestions = []
    for label, smaller in filter_chips(filters, category_names):
        count = build_query(smaller).count()
        if count:
            suggestions.append((f"Remove {label}", smaller, count))
    return suggestions
