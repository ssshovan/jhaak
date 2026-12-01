"""Add / edit product form (fields + validation rules)."""
from flask_wtf import FlaskForm
from wtforms import (DecimalField, IntegerField, MultipleFileField, SelectField, StringField,
                     SubmitField, TextAreaField)
from wtforms.validators import DataRequired, InputRequired, Length, NumberRange, Optional, ValidationError

from app.services import image_service
from app.services.product_service import MAX_TAG_LENGTH, MAX_TAGS


class ProductForm(FlaskForm):
    name = StringField("Product name", validators=[DataRequired(), Length(max=150)])
    # choices are filled in the route from the categories table
    category_id = SelectField("Category", coerce=int, validators=[DataRequired(message="Choose a category.")])
    price = DecimalField("Price (৳)", places=2,
                         validators=[InputRequired(message="Enter a price."),
                                     NumberRange(min=1, max=10_000_000, message="Price must be between ৳1 and ৳1,00,00,000.")])
    stock = IntegerField("Stock", validators=[InputRequired(message="Enter the stock."),
                                              NumberRange(min=0, max=100_000, message="Stock must be between 0 and 100,000.")])
    description = TextAreaField("Description", validators=[Optional(), Length(max=3000)])
    tags = StringField("Search tags", validators=[Optional(), Length(max=255)])
    images = MultipleFileField("Images")

    save = SubmitField("Save product")
    save_draft = SubmitField("Save as draft")

    def validate_tags(self, field):
        parts = [p.strip() for p in (field.data or "").split(",") if p.strip()]
        if len(parts) > MAX_TAGS:
            raise ValidationError(f"Use at most {MAX_TAGS} tags.")
        if any(len(p) > MAX_TAG_LENGTH for p in parts):
            raise ValidationError(f"Each tag can be at most {MAX_TAG_LENGTH} characters.")

    def validate_images(self, field):
        for file in self.uploaded_files():
            if not image_service.has_allowed_extension(file.filename):
                raise ValidationError("Only JPG, PNG or WEBP images are allowed.")
            if not image_service.looks_like_image(file):
                raise ValidationError(f"“{file.filename}” is not a real image file.")

    def uploaded_files(self):
        """Browsers send an empty file when nothing is chosen, so skip those."""
        return [f for f in (self.images.data or []) if f and getattr(f, "filename", "")]
