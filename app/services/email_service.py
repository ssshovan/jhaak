"""Brevo transactional email service (Module 3 - SCRUM-43)."""

from html import escape

import requests
from flask import current_app


API_URL = "https://api.brevo.com/v3/smtp/email"


def is_configured():
    """Check whether Brevo credentials are configured."""
    return bool(
        current_app.config.get("BREVO_API_KEY")
        and current_app.config.get("BREVO_SENDER_EMAIL")
    )


def send_email(recipient_email, subject, text_content, html_content=None):
    """Send a transactional email without interrupting business workflows."""

    if not is_configured():
        return "skipped", "Brevo is not configured."

    if not recipient_email or not recipient_email.strip():
        return "skipped", "Recipient email is missing."

    if html_content is None:
        safe_text = escape(text_content).replace("\n", "<br>")
        html_content = f"<html><body>{safe_text}</body></html>"

    headers = {
        "accept": "application/json",
        "content-type": "application/json",
        "api-key": current_app.config["BREVO_API_KEY"],
    }

    payload = {
        "sender": {
            "name": current_app.config.get(
                "BREVO_SENDER_NAME"
            ) or "Jhaak",
            "email": current_app.config["BREVO_SENDER_EMAIL"],
        },
        "to": [
            {"email": recipient_email.strip()}
        ],
        "subject": subject,
        "textContent": text_content,
        "htmlContent": html_content,
    }

    try:
        response = requests.post(
            API_URL,
            headers=headers,
            json=payload,
            timeout=(3, 8),
            allow_redirects=False,
        )

    except requests.RequestException:
        current_app.logger.warning("Brevo API connection failed.")
        return "failed", "Could not reach Brevo."

    if response.status_code == 201:
        return "sent", "Email accepted by Brevo."

    current_app.logger.warning(
        "Brevo API returned HTTP %s",
        response.status_code,
    )

    return "failed", f"Brevo HTTP {response.status_code}"