"""
My account pages (Module 3 – Shovan):
  /account/alerts         Alert settings: link Telegram, choose which alerts go to Telegram
  /account/notifications  every deal alert, newest first
"""
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models.notification import Notification
from app.services import notification_service as ns
from app.services import telegram_service

account_bp = Blueprint("account", __name__, url_prefix="/account")


# ---------- Alert settings ----------

@account_bp.route("/alerts")
@login_required
def alerts():
    link = ns.get_link(current_user)
    return render_template(
        "account/alerts.html",
        link=link,
        one_time_link=telegram_service.link_for(link.link_token) if link.link_token else None,
        bot_username=telegram_service.bot_username(),
        configured=telegram_service.is_configured(),
        alert_types=ns.ALERT_TYPES,
    )


@account_bp.route("/alerts/connect", methods=["POST"])
@login_required
def connect():
    ns.start_linking(current_user)
    return redirect(url_for("account.alerts"))


@account_bp.route("/alerts/check", methods=["POST"])
@login_required
def check():
    ok, message = ns.check_linking(current_user)
    flash(message, "success" if ok else "warning")
    return redirect(url_for("account.alerts"))


@account_bp.route("/alerts/cancel", methods=["POST"])
@login_required
def cancel():
    ns.cancel_linking(current_user)
    return redirect(url_for("account.alerts"))


@account_bp.route("/alerts/disconnect", methods=["POST"])
@login_required
def disconnect():
    ns.disconnect(current_user)
    flash("Telegram disconnected. You'll still see every alert on your Notifications page.", "info")
    return redirect(url_for("account.alerts"))


@account_bp.route("/alerts/test", methods=["POST"])
@login_required
def test():
    status, detail = ns.send_test(current_user)
    if status == "sent":
        flash("Test message sent. Check your Telegram.", "success")
    else:
        flash(f"Test message not sent: {detail}.", "danger")
    return redirect(url_for("account.alerts"))


@account_bp.route("/alerts/preferences", methods=["POST"])
@login_required
def preferences():
    ns.save_preferences(current_user, request.form.getlist("alerts"))
    flash("Alert preferences saved.", "success")
    return redirect(url_for("account.alerts"))


# ---------- Notifications ----------

@account_bp.route("/notifications")
@login_required
def notifications():
    tab = request.args.get("tab", "all")
    if tab not in ns.TABS:
        tab = "all"
    counts = {key: len(ns.list_for(current_user, key)) for key in ns.TABS}
    return render_template(
        "account/notifications.html",
        notifications=ns.list_for(current_user, tab),
        tab=tab,
        tabs=ns.TABS,
        counts=counts,
        link=ns.get_link(current_user),
    )


@account_bp.route("/notifications/read-all", methods=["POST"])
@login_required
def read_all():
    ns.mark_all_read(current_user)
    return redirect(url_for("account.notifications"))


@account_bp.route("/notifications/<int:note_id>/open")
@login_required
def open_notification(note_id):
    """Mark one alert as read, then go to its deal."""
    note = Notification.query.filter_by(id=note_id, user_id=current_user.id).first_or_404()
    note.is_read = True
    db.session.commit()
    if note.deal_id:
        return redirect(url_for("deals.detail", deal_id=note.deal_id))
    return redirect(url_for("account.notifications"))
