"""Jinja template filters:  {{ product.price|taka }}  ->  ৳1,899"""


def taka(amount):
    if amount is None:
        return ""
    value = float(amount)
    if value == int(value):
        return f"৳{int(value):,}"
    return f"৳{value:,.2f}"


def register_filters(app):
    app.add_template_filter(taka, "taka")
