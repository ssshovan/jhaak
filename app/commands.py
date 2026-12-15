"""
Terminal commands.

    flask --app run.py create-admin

Admins cannot sign up from the website, so the first admin is created here.
"""
import click

from app.extensions import db
from app.models.user import User


@click.command("create-admin")
@click.option("--name", prompt="Admin name")
@click.option("--email", prompt="Admin email")
@click.password_option("--password", prompt="Admin password")
def create_admin(name, email, password):
    email = email.lower().strip()
    if User.query.filter_by(email=email).first():
        click.echo(f"A user with {email} already exists.")
        return
    admin = User(name=name.strip(), email=email, role="admin")
    admin.set_password(password)
    db.session.add(admin)
    db.session.commit()
    click.echo(f"Admin {email} created.")


@click.command("send-deal-result")
@click.argument("deal_id", type=int)
def send_deal_result(deal_id):
    """
    Send the "Deal successful" / "Deal failed" alert for a deal that is already closed.
        flask --app run.py send-deal-result 5
    (Normally the deal-closing job calls notification_service.notify_deal_result(deal) itself.)
    """
    from app.models.deal import Deal
    from app.services.notification_service import notify_deal_result

    deal = db.session.get(Deal, deal_id)
    if deal is None:
        click.echo(f"Deal {deal_id} not found.")
        return
    if deal.status not in ("successful", "failed"):
        click.echo(f"Deal {deal_id} is '{deal.status}'. Close it first (successful or failed).")
        return
    count = notify_deal_result(deal)
    click.echo(f"Deal {deal_id} ({deal.status}): {count} buyer(s) notified.")
