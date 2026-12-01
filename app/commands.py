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
