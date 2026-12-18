import os

from flask import Flask, flash, redirect, render_template, request, url_for
from werkzeug.middleware.proxy_fix import ProxyFix

from config import Config
from app.extensions import csrf, db, login_manager, migrate


def create_app(config_class=Config):

    app = Flask(__name__)
    app.config.from_object(config_class)

    # The host (Render) receives https and forwards plain http to us. This makes url_for()
    # build https links, e.g. the link Stripe sends the buyer back to. No effect on a PC.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)

    # Initialize extensions
    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    login_manager.init_app(app)

    login_manager.login_view = "auth.login"
    login_manager.login_message_category = "warning"

    # Import models
    from app import models  # noqa: F401

    # Import blueprints
    from app.routes.auth import auth_bp
    from app.routes.catalog import catalog_bp
    from app.routes.main import main_bp
    from app.routes.seller_products import seller_products_bp
    from app.routes.pickup_points import pickup_points_bp
    from app.routes.delivery import delivery_bp
    from app.routes.transactions import transactions_bp
    from app.routes.seller_deals import seller_deals_bp
    from app.routes.deals import deals_bp
    from app.routes.account import account_bp
    from app.routes.payments import payments_bp
    from app.routes.orders import orders_bp
    from app.routes.buyer_orders import buyer_orders_bp
    from app.routes.admin import admin_bp
    from app.routes.seller_earnings import seller_earnings_bp

    # Register blueprints
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(seller_products_bp)
    app.register_blueprint(catalog_bp)
    app.register_blueprint(pickup_points_bp)
    app.register_blueprint(delivery_bp)
    app.register_blueprint(transactions_bp)
    app.register_blueprint(seller_deals_bp)
    app.register_blueprint(deals_bp)
    app.register_blueprint(account_bp)
    app.register_blueprint(payments_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(buyer_orders_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(seller_earnings_bp)

    # unread alert count for the bell in the navbar, on every page
    @app.context_processor
    def unread_alerts():
        from flask_login import current_user
        from app.services.notification_service import unread_count
        if current_user.is_authenticated:
            return {"unread_alerts": unread_count(current_user)}
        return {"unread_alerts": 0}

    # Register template filters
    from app.utils.filters import register_filters
    register_filters(app)

    # Register CLI commands
    from app.commands import create_admin, send_deal_result
    app.cli.add_command(create_admin)
    app.cli.add_command(send_deal_result)

    # Error pages
    @app.errorhandler(403)
    def forbidden(e):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(e):
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def too_large(e):
        flash(
            "Those files are too big. Upload images under 8 MB in total.",
            "danger"
        )
        return redirect(
            request.referrer or url_for("main.index")
        )

    # Start background scheduler for auto-closing expired deals
    from app.scheduler import init_scheduler
    if not app.config.get("TESTING"):
        if not app.debug or os.environ.get("WERKZEUG_RUN_MAIN") == "true":
            init_scheduler(app)

    return app