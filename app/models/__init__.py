
"""Import every model here so Flask-Migrate detects all tables."""

from app.models.product import Category, Product, ProductImage  # noqa: F401
from app.models.user import User  # noqa: F401
from app.models.pickup_point import PickupPoint  # noqa: F401
from app.models.delivery import DeliverySelection  # noqa: F401
from app.models.transaction import Transaction, TransactionType, EscrowStatus  # noqa: F401
from app.models.deal import Deal, DealParticipant, DealTier  # noqa: F401
from app.models.order import Order  # noqa: F401
from app.models.order_message import OrderMessage  # noqa: F401
from app.models.pending_checkout import PendingCheckout  # noqa: F401
from app.models.notification import Notification, TelegramLink  # noqa: F401

from app.models.seller_review import SellerReview  # noqa: F401
