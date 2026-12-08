"""Import every model here so Flask-Migrate detects all tables."""
from app.models.product import Category, Product, ProductImage  # noqa: F401
from app.models.user import User  # noqa: F401
from app.models.pickup_point import PickupPoint
from app.models.delivery import DeliverySelection  # noqa: F401
from app.models.transaction import Transaction, TransactionType, EscrowStatus
from app.models.deal import Deal, DealParticipant, DealTier  # noqa: F401
