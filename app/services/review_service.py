
"""Seller rating and review service (Module 3 - SCRUM-42)."""

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.models.seller_review import SellerReview


MAX_REVIEW_LENGTH = 2000


def get_order_review(order_id):
    """Return the existing review for an order."""

    return SellerReview.query.filter_by(
        order_id=order_id
    ).first()


def is_review_eligible(order, buyer_id):
    """Check whether the buyer has completed this order."""

    return (
        order is not None
        and order.participant.buyer_id == buyer_id
        and order.deal.status == "successful"
        and order.status == "Delivered"
        and order.buyer_confirmed_at is not None
    )


def can_review(order, buyer_id):
    """Check eligibility and prevent duplicate reviews."""

    return (
        is_review_eligible(order, buyer_id)
        and get_order_review(order.id) is None
    )


def create_review(order, buyer_id, rating, review):
    """Validate and save a seller review."""

    if not is_review_eligible(order, buyer_id):
        raise ValueError(
            "You can review only your own completed order."
        )

    if get_order_review(order.id) is not None:
        raise ValueError(
            "You have already reviewed this order."
        )

    try:
        rating = int(str(rating).strip())

    except (ValueError, TypeError):
        raise ValueError(
            "Please select a valid star rating."
        )

    if rating < 1 or rating > 5:
        raise ValueError(
            "Rating must be between 1 and 5 stars."
        )

    review = (review or "").strip()

    if not review:
        raise ValueError(
            "Please write a review."
        )

    if len(review) > MAX_REVIEW_LENGTH:
        raise ValueError(
            "Review cannot exceed 2000 characters."
        )

    seller_review = SellerReview(
        order_id=order.id,
        buyer_id=buyer_id,
        seller_id=order.seller.id,
        rating=rating,
        review=review,
    )

    try:
        db.session.add(seller_review)
        db.session.commit()

    except IntegrityError:
        db.session.rollback()

        if get_order_review(order.id) is not None:
            raise ValueError(
                "You have already reviewed this order."
            )

        raise

    return seller_review


def get_seller_rating(seller_id):
    """Return average rating and total review count."""

    average, count = (
        db.session.query(
            func.avg(SellerReview.rating),
            func.count(SellerReview.id),
        )
        .filter(SellerReview.seller_id == seller_id)
        .one()
    )

    return {
        "average_rating": (
            round(float(average), 1)
            if average is not None
            else None
        ),
        "review_count": count,
    }


def get_seller_reviews(seller_id):
    """Return seller reviews, newest first."""

    return (
        SellerReview.query
        .filter_by(seller_id=seller_id)
        .order_by(
            SellerReview.created_at.desc(),
            SellerReview.id.desc(),
        )
        .all()
    )

def get_seller_review_overview(seller_id):
    """Return seller reviews and overall rating distribution."""

    reviews = get_seller_reviews(seller_id)

    rating_counts = {star: 0 for star in range(1, 6)}

    for review in reviews:
        rating_counts[review.rating] += 1

    count = len(reviews)

    average = (
        round(sum(r.rating for r in reviews) / count, 1)
        if count else None
    )

    return {
        "average_rating": average,
        "review_count": count,
        "rating_counts": rating_counts,
        "reviews": reviews,
    }
