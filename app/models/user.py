"""users table: every account (buyer, seller or admin)."""
from datetime import datetime

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app.extensions import db, login_manager


class User(UserMixin, db.Model):
    __tablename__ = "users"

    ROLES = ("buyer", "seller", "admin")

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(20))
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="buyer")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)

    # --- password: we only ever store a hash, never the real password ---
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

    # --- role helpers used in templates and routes ---
    @property
    def is_seller(self):
        return self.role == "seller"

    @property
    def is_admin(self):
        return self.role == "admin"

    @property
    def initials(self):
        """'Nusrat Rahman' -> 'NR' (shown in the navbar avatar)."""
        parts = self.name.split()
        return "".join(p[0] for p in parts[:2]).upper() or "?"

    def __repr__(self):
        return f"<User {self.email} ({self.role})>"


@login_manager.user_loader
def load_user(user_id):
    """Flask-Login calls this on every request to get the logged-in user."""
    return db.session.get(User, int(user_id))
