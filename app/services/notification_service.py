"""
Deal alerts (Module 3 – Shovan).

Every alert is saved in the notifications table (shown on the Notifications page)
and, if the user linked Telegram and left that alert type on, also sent to Telegram.

Linking Telegram:
  1. connect   -> make a one-time code, status "pending"
  2. the buyer opens t.me/<bot>?start=<code> and taps Start
  3. check     -> find "/start <code>" in the bot's messages, save the chat id, status "connected"
"""
import secrets
from datetime import timedelta

from app.extensions import db
from app.models.notification import Notification, TelegramLink
from app.services import telegram_service
from app.utils.filters import taka
from app.utils.timezone import utc_now

LINK_MINUTES = 10           # how long a one-time link works

# alert type -> (label on the settings page, explanation)
ALERT_TYPES = {
    "deal_progress": ("Deal progress", "“2 more people needed!” when someone joins a deal you joined."),
    "deal_success": ("Deal successful", "Final tier price you pay and any extra being refunded."),
    "deal_failed": ("Deal failed & refund", "Full refund started for a deal that didn't reach its group."),
}


# ---------- 1. Telegram link ----------

def get_link(user):
    """The user's telegram_links row (created the first time)."""
    link = TelegramLink.query.filter_by(user_id=user.id).first()
    if link is None:
        link = TelegramLink(user_id=user.id, status="not_connected")
        db.session.add(link)
        db.session.commit()
    return link


def start_linking(user):
    link = get_link(user)
    link.link_token = "JHK" + secrets.token_hex(4).upper()      # e.g. JHK7F3Q9A2B
    link.token_expires_at = utc_now() + timedelta(minutes=LINK_MINUTES)
    link.status = "pending"
    db.session.commit()
    return link


def check_linking(user):
    """
    After the buyer tapped Start. Returns (ok, message).
    """
    link = get_link(user)
    if link.status != "pending" or not link.link_token:
        return False, "Click Connect Telegram first."
    if link.token_expires_at < utc_now():
        link.status, link.link_token = "not_connected", None
        db.session.commit()
        return False, "That link expired. Click Connect Telegram to get a new one."
    if not telegram_service.is_configured():
        return False, "Telegram isn't set up on this server (TELEGRAM_BOT_TOKEN is missing in .env)."

    found = telegram_service.find_start_message(link.link_token)
    if found is None:
        return False, "We couldn't find your Start yet. Tap Start in the bot chat, then try again."

    link.chat_id, link.telegram_username = found
    link.status, link.link_token, link.token_expires_at = "connected", None, None
    link.linked_at = utc_now()
    db.session.commit()
    telegram_service.send_message(link.chat_id, f"Hi {user.name}! Your Telegram is now linked to Jhaak. "
                                                "You will get your group deal alerts here.")
    return True, "Telegram linked successfully."


def cancel_linking(user):
    link = get_link(user)
    link.status, link.link_token, link.token_expires_at = "not_connected", None, None
    db.session.commit()


def disconnect(user):
    link = get_link(user)
    link.status = "not_connected"
    link.chat_id = link.telegram_username = link.link_token = link.token_expires_at = link.linked_at = None
    db.session.commit()


def save_preferences(user, switched_on):
    """switched_on = the alert types whose switch is on, e.g. ["deal_progress", "deal_failed"]."""
    link = get_link(user)
    for alert_type in ALERT_TYPES:
        setattr(link, f"alert_{alert_type}", alert_type in switched_on)
    db.session.commit()


def send_test(user):
    link = get_link(user)
    status, detail = telegram_service.send_message(
        link.chat_id, "Test alert from Jhaak: your group deal notifications are working.")
    _remember_problem(link, status, detail)
    return status, detail


def _remember_problem(link, status, detail):
    """If Telegram says the bot is blocked, show the 'connection problem' state."""
    if status == "failed" and detail == "blocked":
        link.status = "problem"
        db.session.commit()


# ---------- 2. sending alerts ----------

def notify(user, deal, alert_type, title, message):
    """Save one alert for one user and send it to Telegram if they want it there."""
    link = get_link(user)
    if link.status != "connected":
        telegram_status = "not_connected"
    elif not getattr(link, f"alert_{alert_type}", True):
        telegram_status = "off"
    else:
        telegram_status, detail = telegram_service.send_message(link.chat_id, f"{title}\n{message}")
        _remember_problem(link, telegram_status, detail)

    note = Notification(user_id=user.id, deal_id=deal.id if deal else None, type=alert_type,
                        title=title, message=message, telegram_status=telegram_status)
    db.session.add(note)
    db.session.commit()
    return note


def progress_text(deal):
    """Title + message for a 'deal progress' alert, worked out from the deal's numbers."""
    name = deal.product.name
    if deal.buyers_to_minimum:
        n = deal.buyers_to_minimum
        title = f"{n} more buyer{'s' if n > 1 else ''} needed!"
        message = (f"{name}: {deal.joined_count} of {deal.min_group_size} buyers have joined. "
                   f"If {n} more join before the deadline, the deal goes ahead.")
    elif deal.next_tier:
        n = deal.buyers_to_next_tier
        title = "Group reached! Next tier is close"
        message = (f"{name}: {deal.joined_count} buyers joined, so the deal will go ahead. "
                   f"{n} more unlock {taka(deal.next_tier.price)} for everyone.")
    else:
        title = "Best price reached!"
        message = f"{name}: the group unlocked the lowest tier, {taka(deal.current_price)}."
    return title, message


def notify_deal_progress(deal):
    """Call this after a buyer joins: every buyer in the deal gets the new numbers."""
    title, message = progress_text(deal)
    for participant in deal.participants:
        notify(participant.buyer, deal, "deal_progress", title, message)


def result_text(deal, participant):
    """Title + message for one buyer when a deal has closed (SCRUM-41)."""
    name = deal.product.name
    if deal.status == "successful":
        refund = max(deal.starting_price - deal.current_price, 0)   # paid the starting price, owes the final tier price
        title = "Deal successful"
        message = (f"{name}: {deal.joined_count} buyers joined, so the {taka(deal.current_price)} tier was reached. "
                   f"You pay {taka(deal.current_price)}.")
        if refund:
            message += f" The extra {taka(refund)} from your {taka(deal.starting_price)} payment is being refunded."
        return "deal_success", title, message
    title = "Deal failed — full refund started"
    message = (f"{name}: only {deal.joined_count} of the {deal.min_group_size} buyers needed joined before the deadline. "
               f"Your {taka(participant.amount_paid)} payment is being refunded in full.")
    return "deal_failed", title, message


def notify_deal_result(deal):
    """
    Call this right after a deal is closed (status set to "successful" or "failed"),
    e.g. from the scheduled closing job or the admin "Close now" button.
    Every buyer gets the result. Returns how many buyers were told.
    """
    if deal.status not in ("successful", "failed"):
        return 0
    for participant in deal.participants:
        alert_type, title, message = result_text(deal, participant)
        notify(participant.buyer, deal, alert_type, title, message)
    return len(deal.participants)


# ---------- 3. reading alerts ----------

def unread_count(user):
    return Notification.query.filter_by(user_id=user.id, is_read=False).count()


# tab on the Notifications page -> which alert types it shows
TABS = {
    "all": ("All", None),
    "progress": ("Deal progress", ["deal_progress"]),
    "results": ("Deal results", ["deal_success", "deal_failed"]),
    "unread": ("Unread", None),
}


def list_for(user, tab="all"):
    query = Notification.query.filter_by(user_id=user.id)
    if tab == "unread":
        query = query.filter_by(is_read=False)
    elif TABS.get(tab, (None, None))[1]:
        query = query.filter(Notification.type.in_(TABS[tab][1]))
    return query.order_by(Notification.created_at.desc(), Notification.id.desc()).all()


def mark_all_read(user):
    Notification.query.filter_by(user_id=user.id, is_read=False).update({"is_read": True})
    db.session.commit()
