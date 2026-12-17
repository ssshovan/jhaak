from flask import Blueprint, abort, flash, redirect, url_for
from flask_login import current_user, login_required

from app.models.deal import Deal
from app.services.deal_service import close_deal

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")


def _require_admin():
    if not current_user.is_authenticated or not current_user.is_admin:
        abort(403)


@admin_bp.route("/deals/<int:deal_id>/close", methods=["POST"])
@login_required
def close_deal_now(deal_id):
    _require_admin()
    deal = Deal.query.get_or_404(deal_id)

    result = close_deal(deal, forced=True)
    if result["skipped"]:
        flash(f"Deal #{deal.id} could not be closed: {result['reason']}.", "warning")
    elif result["failed_refunds"]:
        flash(
            f"Deal #{deal.id} marked {result['status']}, "
            f"refunded {result['refunded_count']} buyer(s), "
            f"{len(result['failed_refunds'])} refund(s) failed.",
            "warning",
        )
    else:
        flash(
            f"Deal #{deal.id} closed as {result['status']} "
            f"({result['refunded_count']} refund(s) processed).",
            "success",
        )

    return redirect(url_for("deals.detail", deal_id=deal.id))