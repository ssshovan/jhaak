"""
Flask extensions are created here (without an app) and connected to the app
inside create_app(). Any file can then do:  from app.extensions import db
"""
from flask_login import LoginManager
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import CSRFProtect

db = SQLAlchemy()          # ORM: talk to MySQL with Python classes
migrate = Migrate()        # database schema changes: flask db migrate / upgrade
login_manager = LoginManager()  # who is logged in (session cookie)
csrf = CSRFProtect()       # protects every POST form against CSRF attacks
