"""
Module 3 – Telegram deal notifications (Shovan):
  telegram_links  one row per user: is Telegram linked, the chat id, and which alerts are on
  notifications   every alert a user got (shown on the Notifications page, also sent to Telegram)
"""
from datetime import datetime

from app.extensions import db


class TelegramLink(db.Model):
    __tablename__ = "telegram_links"

    # not_connected -> pending (link created, waiting for Start) -> connected
    # problem = Telegram refused a message (bot blocked / chat deleted)
    STATUSES = ("not_connected", "pending", "connected", "problem")

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, unique=True)
    status = db.Column(db.String(15), nullable=False, default="not_connected")
    chat_id = db.Column(db.String(32))                # Telegram chat to send messages to
    telegram_username = db.Column(db.String(64))      # shown as @username on the settings page
    link_token = db.Column(db.String(32), unique=True)  # the one-time code in t.me/<bot>?start=<code>
    token_expires_at = db.Column(db.DateTime)
    linked_at = db.Column(db.DateTime)

    # which alerts also go to Telegram (every alert is always saved in-app)
    alert_deal_progress = db.Column(db.Boolean, nullable=False, default=True)
    alert_deal_success = db.Column(db.Boolean, nullable=False, default=True)
    alert_deal_failed = db.Column(db.Boolean, nullable=False, default=True)

    user = db.relationship("User", backref=db.backref("telegram_link", uselist=False))


class Notification(db.Model):
    __tablename__ = "notifications"

    # type -> what the alert is about (also decides its icon and colour)
    TYPES = ("deal_progress", "deal_success", "deal_failed", "test")

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    deal_id = db.Column(db.Integer, db.ForeignKey("deals.id", ondelete="SET NULL"), nullable=True)
    type = db.Column(db.String(20), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    # sent / off (switched off) / not_connected / failed / skipped (no bot token)
    telegram_status = db.Column(db.String(20), nullable=False, default="not_connected")
    is_read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)

    user = db.relationship("User")
    deal = db.relationship("Deal")
