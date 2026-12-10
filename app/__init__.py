"""
Application factory.

Project layout (MVC):
  models/     M  - database tables (SQLAlchemy classes)
  templates/  V  - HTML pages (Jinja + Bootstrap)
  routes/     C  - URLs; one Blueprint per feature
  services/      - business logic and external APIs
  forms/         - form fields + validation (Flask-WTF)
"""
from flask import Flask, flash, redirect, render_template, request, url_for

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
    from app.routes.catalog import catalog_bp
    from app.routes.main import main_bp
    from app.routes.seller_products import seller_products_bp
    from app.routes.pickup_points import pickup_points_bp
    from app.routes.delivery import delivery_bp
    from app.routes.transactions import transactions_bp
    from app.routes.seller_deals import seller_deals_bp
    from app.routes.deals import deals_bp
    from app.routes.payments import payments_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(seller_products_bp)
    app.register_blueprint(catalog_bp)
    app.register_blueprint(pickup_points_bp)
    app.register_blueprint(delivery_bp)
    app.register_blueprint(transactions_bp)
    app.register_blueprint(seller_deals_bp)
    app.register_blueprint(deals_bp)
    app.register_blueprint(payments_bp)

    # template filters ({{ price|taka }})
    from app.utils.filters import register_filters

    register_filters(app)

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

    @app.errorhandler(413)
    def too_large(e):
        flash("Those files are too big. Upload images under 8 MB in total.", "danger")
        return redirect(request.referrer or url_for("main.index"))

    return app