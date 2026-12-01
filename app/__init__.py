"""
Application factory.

Project layout (MVC):
  models/     M  - database tables (SQLAlchemy classes)
  templates/  V  - HTML pages (Jinja + Bootstrap)
  routes/     C  - URLs; one Blueprint per feature
  services/      - business logic and external APIs
  forms/         - form fields + validation (Flask-WTF)
"""
from flask import Flask, render_template

from config import Config
from app.extensions import csrf, db, login_manager, migrate


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # 1. connect extensions to this app
    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"  # where @login_required sends guests
    login_manager.login_message_category = "warning"

    # 2. import models so Flask-Migrate can see every table
    from app import models  # noqa: F401

    # 3. register blueprints (each feature = one blueprint)
    from app.routes.auth import auth_bp
    from app.routes.main import main_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)

    # 4. terminal commands (flask --app run.py create-admin)
    from app.commands import create_admin

    app.cli.add_command(create_admin)

    # 5. error pages
    @app.errorhandler(403)
    def forbidden(e):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template("errors/404.html"), 404

    return app
