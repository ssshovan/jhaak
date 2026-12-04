from math import isfinite

from flask_wtf import FlaskForm
from wtforms import StringField, FloatField, BooleanField, SubmitField
from wtforms.validators import (
    DataRequired, InputRequired, Length,
    NumberRange, ValidationError
)


def finite_coordinate(form, field):
    if field.data is None or not isfinite(field.data):
        raise ValidationError("Enter a valid coordinate.")


class PickupPointForm(FlaskForm):
    address = StringField(
        "Pickup address",
        validators=[DataRequired(), Length(max=500)]
    )

    latitude = FloatField(
        "Latitude",
        validators=[
            InputRequired(),
            finite_coordinate,
            NumberRange(min=-90, max=90)
        ]
    )

    longitude = FloatField(
        "Longitude",
        validators=[
            InputRequired(),
            finite_coordinate,
            NumberRange(min=-180, max=180)
        ]
    )

    is_active = BooleanField("Active", default=True)

    submit = SubmitField("Save pickup point")