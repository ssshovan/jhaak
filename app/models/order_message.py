
"""Buyer-seller messages for an order problem conversation."""

from datetime import datetime

from app.extensions import db


class OrderMessage(db.Model):
    __tablename__ = "order_messages"

    id = db.Column(db.Integer, primary_key=True)

    order_id = db.Column(
        db.Integer,
        db.ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    sender_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    message = db.Column(db.Text, nullable=False)

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    order = db.relationship(
        "Order",
        backref=db.backref(
            "conversation_messages",
            lazy=True,
            cascade="all, delete-orphan",
            order_by="OrderMessage.created_at",
        ),
    )

    sender = db.relationship("User")

    def __repr__(self):
        return f"<OrderMessage {self.id} order={self.order_id}>"
