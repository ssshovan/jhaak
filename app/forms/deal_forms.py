"""Seller form: start a group deal (fields + simple checks; business rules are in deal_service)."""
from flask_wtf import FlaskForm
from wtforms import DateTimeLocalField, DecimalField, IntegerField, SelectField, SubmitField
from wtforms.validators import DataRequired, InputRequired, NumberRange, Optional

from app.services.deal_service import MIN_GROUP_SIZE

PRICE = NumberRange(min=1, max=10_000_000, message="Enter a price between ৳1 and ৳1,00,00,000.")
BUYERS = NumberRange(min=2, max=100_000, message="Enter at least 2 buyers.")


class DealForm(FlaskForm):
    # choices are filled in the route with the seller's eligible products
    product_id = SelectField("Product", coerce=int, validators=[DataRequired(message="Choose a product.")])
    min_group_size = IntegerField(
        "Minimum group size",
        validators=[InputRequired(message="Enter the minimum group size."),
                    NumberRange(min=MIN_GROUP_SIZE, max=100_000, message=f"At least {MIN_GROUP_SIZE} buyers.")],
    )
    deadline = DateTimeLocalField("Deadline", format="%Y-%m-%dT%H:%M",
                                  validators=[InputRequired(message="Choose a deadline.")])

    tier1_price = DecimalField("Starting price (৳)", places=2,
                               validators=[InputRequired(message="Enter the starting price."), PRICE])
    tier2_buyers = IntegerField("Tier 2: from how many buyers", validators=[Optional(), BUYERS])
    tier2_price = DecimalField("Tier 2 price (৳)", places=2, validators=[Optional(), PRICE])
    tier3_buyers = IntegerField("Tier 3: from how many buyers", validators=[Optional(), BUYERS])
    tier3_price = DecimalField("Tier 3 price (৳)", places=2, validators=[Optional(), PRICE])

    submit = SubmitField("Start group deal")
