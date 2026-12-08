"""
Group deals (Module 2):
  deals              one group deal for one product (minimum group size + deadline)
  deal_tiers         up to 3 price tiers: the more buyers join, the lower the price
  deal_participants  the buyers who joined a deal (added after payment, Module 2 join feature)

Example deal:  min group size 10, deadline Friday 9 PM
  tier 1: from 1 buyer   -> ৳19,500   (starting price, paid when joining)
  tier 2: from 10 buyers -> ৳18,200
  tier 3: from 20 buyers -> ৳17,500
"""
from datetime import datetime

from app.extensions import db
from app.utils.timezone import utc_now


class Deal(db.Model):
    __tablename__ = "deals"

    # open      -> buyers can join until the deadline
    # successful / failed -> set when the deal closes (Module 3 scheduled job)
    # cancelled -> seller cancelled it before anyone joined
    STATUSES = ("open", "successful", "failed", "cancelled")

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    min_group_size = db.Column(db.Integer, nullable=False)       # buyers needed for the deal to succeed
    deadline = db.Column(db.DateTime, nullable=False, index=True)  # stored in UTC
    status = db.Column(db.String(12), nullable=False, default="open", index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    product = db.relationship("Product", backref=db.backref("deals", lazy="dynamic"))
    tiers = db.relationship("DealTier", back_populates="deal", order_by="DealTier.min_buyers",
                            cascade="all, delete-orphan")
    participants = db.relationship("DealParticipant", back_populates="deal",
                                   cascade="all, delete-orphan")

    # ---------- numbers used by the deal page and cards ----------
    @property
    def seller(self):
        return self.product.seller

    @property
    def joined_count(self):
        return len(self.participants)

    @property
    def current_tier(self):
        """The best (cheapest) tier the group has unlocked so far; tier 1 is always unlocked."""
        unlocked = [t for t in self.tiers if self.joined_count >= t.min_buyers]
        return unlocked[-1] if unlocked else self.tiers[0]

    @property
    def current_price(self):
        return self.current_tier.price

    @property
    def starting_price(self):
        return self.tiers[0].price

    @property
    def next_tier(self):
        """The next tier still locked, or None when the best tier is reached.
        Tier 1 (the starting price) is always unlocked, so it is never the 'next' tier."""
        for tier in self.tiers[1:]:
            if tier.min_buyers > self.joined_count:
                return tier
        return None

    @property
    def buyers_to_next_tier(self):
        return self.next_tier.min_buyers - self.joined_count if self.next_tier else 0

    @property
    def buyers_to_minimum(self):
        return max(self.min_group_size - self.joined_count, 0)

    @property
    def progress_percent(self):
        """Progress toward the minimum group size (0-100), for the progress bar."""
        return min(100, round(100 * self.joined_count / self.min_group_size))

    @property
    def is_expired(self):
        return self.deadline <= utc_now()

    @property
    def is_joinable(self):
        return self.status == "open" and not self.is_expired

    def __repr__(self):
        return f"<Deal {self.id} product={self.product_id} {self.status}>"


class DealTier(db.Model):
    __tablename__ = "deal_tiers"

    id = db.Column(db.Integer, primary_key=True)
    deal_id = db.Column(db.Integer, db.ForeignKey("deals.id", ondelete="CASCADE"), nullable=False, index=True)
    min_buyers = db.Column(db.Integer, nullable=False)          # tier unlocks when this many buyers joined
    price = db.Column(db.Numeric(10, 2), nullable=False)        # price per unit at this tier

    deal = db.relationship("Deal", back_populates="tiers")

    __table_args__ = (db.UniqueConstraint("deal_id", "min_buyers", name="uq_deal_tier_size"),)


class DealParticipant(db.Model):
    """One row per buyer who joined a deal (created by the join/payment feature)."""
    __tablename__ = "deal_participants"

    id = db.Column(db.Integer, primary_key=True)
    deal_id = db.Column(db.Integer, db.ForeignKey("deals.id", ondelete="CASCADE"), nullable=False, index=True)
    buyer_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    amount_paid = db.Column(db.Numeric(10, 2), nullable=False)  # starting tier price (+ delivery) held in escrow
    transaction_id = db.Column(db.Integer, db.ForeignKey("transactions.id"), nullable=True)
    joined_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    deal = db.relationship("Deal", back_populates="participants")
    buyer = db.relationship("User")

    # a buyer can join the same deal only once
    __table_args__ = (db.UniqueConstraint("deal_id", "buyer_id", name="uq_deal_participant"),)
