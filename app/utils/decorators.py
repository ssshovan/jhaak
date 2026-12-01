"""Reusable route decorators."""
from functools import wraps

from flask import abort
from flask_login import current_user, login_required


def role_required(*roles):
    """
    Only let users with one of these roles open the page.

        @bp.route("/seller/products")
        @role_required("seller")
        def my_products(): ...

    Not logged in -> sent to the login page.  Wrong role -> 403 page.
    """
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator
