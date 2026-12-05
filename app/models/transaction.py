from datetime import datetime
from enum import Enum
from app.extensions import db


class TransactionType(str, Enum):
    PAYMENT = "PAYMENT"         # Buyer pays into escrow
    REFUND = "REFUND"           # Escrow returned to buyer
    PAYOUT = "PAYOUT"           # Net funds disbursed to seller
    COMMISSION = "COMMISSION"   # Platform fee retained by Jhaak


class EscrowStatus(str, Enum):
    HELD = "Held"
    RELEASED = "Released"
    REFUNDED = "Refunded"


class Transaction(db.Model):
    __tablename__ = "transactions"

    id = db.Column(db.Integer, primary_key=True)
    reference_code = db.Column(db.String(50), unique=True, nullable=False, index=True)

    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    deal_id = db.Column(db.Integer, nullable=True, index=True)

    transaction_type = db.Column(db.Enum(TransactionType), nullable=False)
    amount = db.Column(db.Numeric(10, 2), nullable=False)
    currency = db.Column(db.String(10), default="BDT", nullable=False)

    # Applies to buyer PAYMENT records (Held / Released / Refunded)
    escrow_status = db.Column(db.Enum(EscrowStatus), nullable=True)

    gateway_tran_id = db.Column(db.String(100), nullable=True)
    description = db.Column(db.String(255), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(
        db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False
    )

    def __repr__(self):
        return f"<Transaction {self.reference_code} {self.transaction_type.value}>"