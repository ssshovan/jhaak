"""Buyer delivery selection form."""

from flask_wtf import FlaskForm

from wtforms import (
    RadioField, SelectField,
    TextAreaField, SubmitField
)

from wtforms.validators import InputRequired, Length


class DeliveryForm(FlaskForm):

    delivery_method = RadioField(
        "Delivery method",
        choices=[
            ("pickup", "Pickup Point"),
            ("home", "Home Delivery")
        ],
        validators=[InputRequired()],
        default="home"
    )

    pickup_point_id = SelectField(
        "Select pickup point",
        coerce=int,
        choices=[],
        default=0
    )

    region = SelectField(
        "Delivery region",
        choices=[
            ("", "Choose delivery region"),
            ("inside", "Inside Dhaka"),
            ("outside", "Outside Dhaka")
        ],
        default=""
    )

    address = TextAreaField(
        "Home delivery address",
        validators=[Length(max=500)]
    )

    submit = SubmitField("Confirm delivery option")