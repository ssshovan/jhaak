"""Transaction ledger pages."""

from flask import Blueprint, abort, render_template, request
from flask_login import current_user, login_required

from app.extensions import db
from app.models.transaction import EscrowStatus, Transaction, TransactionType
from app.services import transaction_service


transactions_bp = Blueprint(
    "transactions",
    __name__,
    url_prefix="/transactions",
)


@transactions_bp.route("/", methods=["GET"])
@login_required
def index():
    tx_type = request.args.get("type", "").strip()
    escrow_status = request.args.get("escrow_status", "").strip()

    is_admin = getattr(current_user, "role", None) == "admin"
    scoped_user_id = None if is_admin else current_user.id

    transactions = transaction_service.get_ledger_transactions(
        user_id=scoped_user_id,
        tx_type=tx_type or None,
        escrow_status=escrow_status or None,
    )
    summary = transaction_service.get_ledger_summary(transactions)

    return render_template(
        "transactions/index.html",
        transactions=transactions,
        summary=summary,
        selected_type=tx_type,
        selected_escrow=escrow_status,
        transaction_types=TransactionType,
        escrow_statuses=EscrowStatus,
        is_admin=is_admin,
    )


@transactions_bp.route("/<string:reference_code>", methods=["GET"])
@login_required
def detail(reference_code: str):
    tx = db.session.scalar(
        db.select(Transaction).where(Transaction.reference_code == reference_code)
    )
    if not tx:
        abort(404)

    is_admin = getattr(current_user, "role", None) == "admin"
    if not is_admin and tx.user_id != current_user.id:
        abort(403)

    return render_template(
        "transactions/detail.html",
        tx=tx,
        is_admin=is_admin,
    )