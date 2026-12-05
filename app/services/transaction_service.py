import uuid
from decimal import Decimal
from app.extensions import db
from app.models.transaction import Transaction, TransactionType, EscrowStatus


def generate_reference_code(tx_type: TransactionType) -> str:
    prefix_map = {
        TransactionType.PAYMENT: "PAY",
        TransactionType.REFUND: "RFD",
        TransactionType.PAYOUT: "PYO",
        TransactionType.COMMISSION: "COM",
    }
    prefix = prefix_map.get(tx_type, "TXN")
    return f"JHK-{prefix}-{uuid.uuid4().hex[:10].upper()}"


def record_transaction(
    *,
    user_id: int,
    transaction_type: TransactionType,
    amount: Decimal | float | str,
    deal_id: int | None = None,
    escrow_status: EscrowStatus | None = None,
    gateway_tran_id: str | None = None,
    description: str | None = None,
    currency: str = "BDT",
) -> Transaction:
    if transaction_type == TransactionType.PAYMENT and escrow_status is None:
        escrow_status = EscrowStatus.HELD

    tx = Transaction(
        reference_code=generate_reference_code(transaction_type),
        user_id=user_id,
        deal_id=deal_id,
        transaction_type=transaction_type,
        amount=Decimal(str(amount)),
        currency=currency,
        escrow_status=escrow_status,
        gateway_tran_id=gateway_tran_id,
        description=description,
    )
    db.session.add(tx)
    db.session.commit()
    return tx


def update_escrow_status(transaction_id: int, new_status: EscrowStatus) -> Transaction:
    tx = db.session.get(Transaction, transaction_id)
    if not tx:
        raise ValueError(f"Transaction {transaction_id} not found.")
    if tx.transaction_type != TransactionType.PAYMENT:
        raise ValueError("Escrow status can only be updated on PAYMENT transactions.")

    tx.escrow_status = new_status
    db.session.commit()
    return tx


def get_ledger_transactions(
    *,
    user_id: int | None = None,
    tx_type: str | None = None,
    escrow_status: str | None = None,
) -> list[Transaction]:
    query = Transaction.query

    if user_id is not None:
        query = query.filter(Transaction.user_id == user_id)

    if tx_type:
        try:
            query = query.filter(Transaction.transaction_type == TransactionType(tx_type))
        except ValueError:
            pass

    if escrow_status:
        try:
            query = query.filter(Transaction.escrow_status == EscrowStatus(escrow_status))
        except ValueError:
            pass

    return query.order_by(Transaction.created_at.desc()).all()


def get_ledger_summary(transactions: list[Transaction]) -> dict[str, Decimal]:
    summary = {
        "total_payments": Decimal("0.00"),
        "total_held": Decimal("0.00"),
        "total_payouts": Decimal("0.00"),
        "total_refunds": Decimal("0.00"),
        "total_commission": Decimal("0.00"),
    }
    for tx in transactions:
        amt = tx.amount or Decimal("0.00")
        if tx.transaction_type == TransactionType.PAYMENT:
            summary["total_payments"] += amt
            if tx.escrow_status == EscrowStatus.HELD:
                summary["total_held"] += amt
        elif tx.transaction_type == TransactionType.PAYOUT:
            summary["total_payouts"] += amt
        elif tx.transaction_type == TransactionType.REFUND:
            summary["total_refunds"] += amt
        elif tx.transaction_type == TransactionType.COMMISSION:
            summary["total_commission"] += amt
    return summary