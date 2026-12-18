"""Seller earnings report and commission charts."""

from flask import Blueprint, render_template, request
from flask_login import current_user

from app.services import escrow_service
from app.utils.decorators import role_required


seller_earnings_bp = Blueprint(
    "seller_earnings",
    __name__,
    url_prefix="/seller/earnings",
)


@seller_earnings_bp.route("/", methods=["GET"])
@role_required("seller")
def index():
    months = request.args.get("months", default=6, type=int)
    if months not in (3, 6, 12):
        months = 6

    report = escrow_service.get_seller_earnings_report(
        seller_id=current_user.id,
        months_back=months,
    )

    return render_template(
        "seller_earnings/index.html",
        report=report,
        selected_months=months,
    )