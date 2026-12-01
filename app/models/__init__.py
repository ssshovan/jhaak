"""Import every model here so Flask-Migrate detects all tables."""
from app.models.user import User  # noqa: F401
