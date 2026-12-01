"""Signup and login forms (fields + validation rules)."""
from flask_wtf import FlaskForm
from wtforms import BooleanField, EmailField, PasswordField, SelectField, StringField, SubmitField
from wtforms.validators import DataRequired, Email, EqualTo, Length, Optional, Regexp, ValidationError

from app.models.user import User


class SignupForm(FlaskForm):
    name = StringField("Full name", validators=[DataRequired(), Length(max=100)])
    email = EmailField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    phone = StringField(
        "Phone (optional)",
        validators=[Optional(), Regexp(r"^\+?[0-9]{11,14}$", message="Enter a valid phone number, e.g. 01712345678")],
    )
    # admins are never created from the signup page (see: flask create-admin)
    role = SelectField("I want to", choices=[("buyer", "Buy products"), ("seller", "Sell products")])
    password = PasswordField("Password", validators=[DataRequired(), Length(min=6, max=128)])
    confirm = PasswordField("Confirm password", validators=[DataRequired(), EqualTo("password", message="Passwords do not match")])
    submit = SubmitField("Create account")

    def validate_email(self, field):
        """WTForms runs validate_<fieldname> automatically."""
        if User.query.filter_by(email=field.data.lower().strip()).first():
            raise ValidationError("An account with this email already exists.")


class LoginForm(FlaskForm):
    email = EmailField("Email", validators=[DataRequired(), Email()])
    password = PasswordField("Password", validators=[DataRequired()])
    remember = BooleanField("Remember me")
    submit = SubmitField("Log in")
