import logging
from apscheduler.schedulers.background import BackgroundScheduler

from app.services.deal_service import close_expired_deals

logger = logging.getLogger(__name__)
scheduler = BackgroundScheduler()


def _run_close_expired_deals(app):
    with app.app_context():
        try:
            results = close_expired_deals()
            for r in results:
                logger.info("Auto-closed deal %s: %s", r["deal_id"], r)
        except Exception:
            logger.exception("Error while running close_expired_deals job")


def init_scheduler(app):
    """Attach the deal-closing job once (guarded against Flask reloader duplicates)."""
    if scheduler.running:
        return

    scheduler.add_job(
        func=_run_close_expired_deals,
        args=[app],
        trigger="interval",
        minutes=1,  # adjust to 5 min if you prefer
        id="close_expired_deals",
        replace_existing=True,
        max_instances=1,
    )
    scheduler.start()