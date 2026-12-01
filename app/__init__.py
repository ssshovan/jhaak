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
from app.extensions import csrf, db, migrate


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # 1. connect extensions to this app
    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)

    # 2. import models so Flask-Migrate can see every table
    from app import models  # noqa: F401

    # 3. register blueprints (each feature = one blueprint)
    from app.routes.main import main_bp

    app.register_blueprint(main_bp)

    # 4. error pages
    @app.errorhandler(403)
    def forbidden(e):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template("errors/404.html"), 404

    return app
