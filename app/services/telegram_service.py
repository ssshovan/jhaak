"""
Talks to the Telegram Bot API (https://core.telegram.org/bots/api).
Only two calls are used:
  sendMessage  -> send an alert to a buyer's chat
  getUpdates   -> read the messages people sent to our bot (to find "/start <code>")

Settings in .env:
  TELEGRAM_BOT_TOKEN=123456:ABC...     (from @BotFather)
  TELEGRAM_BOT_USERNAME=JhaakDealsBot
Without a token nothing is sent and every function says "skipped".
"""
import requests
from flask import current_app

API_URL = "https://api.telegram.org/bot{token}/{method}"


def bot_token():
    return current_app.config.get("TELEGRAM_BOT_TOKEN")


def bot_username():
    return current_app.config.get("TELEGRAM_BOT_USERNAME") or "JhaakDealsBot"


def is_configured():
    return bool(bot_token())


def link_for(code):
    """The one-time link a buyer opens:  https://t.me/JhaakDealsBot?start=<code>"""
    return f"https://t.me/{bot_username()}?start={code}"


def send_message(chat_id, text):
    """
    Send one message. Returns (status, detail):
      ("sent", None)            delivered
      ("skipped", reason)       no bot token in .env
      ("failed", "blocked")     the buyer blocked the bot / deleted the chat
      ("failed", reason)        any other problem
    """
    if not is_configured():
        return "skipped", "TELEGRAM_BOT_TOKEN is not set in .env"
    try:
        response = requests.post(
            API_URL.format(token=bot_token(), method="sendMessage"),
            json={"chat_id": chat_id, "text": text},
            timeout=10,
        )
        data = response.json()
    except requests.RequestException:
        return "failed", "Could not reach Telegram"

    if data.get("ok"):
        return "sent", None
    if response.status_code in (400, 403):      # blocked bot or unknown chat
        return "failed", "blocked"
    return "failed", data.get("description", "Telegram error")


def find_start_message(code):
    """
    Look through the bot's recent messages for "/start <code>".
    Returns (chat_id, username) of the person who tapped Start, or None.
    """
    if not is_configured():
        return None
    try:
        data = requests.get(API_URL.format(token=bot_token(), method="getUpdates"), timeout=10).json()
    except requests.RequestException:
        return None

    for update in data.get("result", []):
        message = update.get("message") or {}
        if message.get("text", "").strip() == f"/start {code}":
            chat = message["chat"]
            return str(chat["id"]), chat.get("username")
    return None
