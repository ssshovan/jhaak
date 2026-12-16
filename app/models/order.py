
"""Order tracking and buyer-seller conversations."""

from datetime import date, datetime

from app.extensions import db


class Order(db.Model):
    __tablename__ = "orders"

    STATUSES = ("Confirmed", "Packed", "Shipped", "Delivered")
    CONVERSATION_STATUSES = ("open", "closed")

    id = db.Column(db.Integer, primary_key=True)

    participant_id = db.Column(
        db.Integer,
        db.ForeignKey("deal_participants.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True
    )

    delivery_selection_id = db.Column(
        db.Integer,
        db.ForeignKey("delivery_selections.id", ondelete="SET NULL"),
        nullable=True,
        index=True
    )

    delivery_method = db.Column(db.String(20), nullable=False)
    delivery_region = db.Column(db.String(20), nullable=True)
    delivery_address = db.Column(db.String(500), nullable=False)
    delivery_charge = db.Column(db.Numeric(10, 2), nullable=False)

    expected_delivery_date = db.Column(db.Date, nullable=True)

    status = db.Column(
        db.String(20),
        nullable=False,
        default="Confirmed",
        index=True
    )

    buyer_confirmed_at = db.Column(db.DateTime, nullable=True)

    # Original complaint fields retained for backward compatibility.
    problem_report = db.Column(db.Text, nullable=True)
    problem_reported_at = db.Column(db.DateTime, nullable=True)

    # Buyer-seller conversation fields.
    conversation_status = db.Column(
        db.String(20),
        nullable=False,
        default="open",
        server_default="open"
    )

    conversation_closed_at = db.Column(
        db.DateTime,
        nullable=True
    )

    created_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow
    )

    updated_at = db.Column(
        db.DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow
    )

    participant = db.relationship(
        "DealParticipant",
        backref=db.backref("order", uselist=False)
    )

    delivery_selection = db.relationship("DeliverySelection")

    @property
    def buyer(self):
        return self.participant.buyer

    @property
    def deal(self):
        return self.participant.deal

    @property
    def product(self):
        return self.participant.deal.product

    @property
    def seller(self):
        return self.participant.deal.product.seller

    @property
    def is_late(self):
        return (
            self.expected_delivery_date is not None
            and self.expected_delivery_date < date.today()
            and self.status != "Delivered"
        )

    @property
    def is_conversation_open(self):
        return self.conversation_status == "open"

    def __repr__(self):
        return (
            f"<Order {self.id} "
            f"participant={self.participant_id} "
            f"status={self.status}>"
        )
