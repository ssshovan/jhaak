from app.extensions import db
from app.models.pickup_point import PickupPoint


def get_all_points():
    return PickupPoint.query.order_by(
        PickupPoint.created_at.desc()
    ).all()


def create_point(form):
    point = PickupPoint(
        address=form.address.data.strip(),
        latitude=form.latitude.data,
        longitude=form.longitude.data,
        is_active=form.is_active.data
    )

    db.session.add(point)
    db.session.commit()

    return point


def update_point(point, form):
    point.address = form.address.data.strip()
    point.latitude = form.latitude.data
    point.longitude = form.longitude.data
    point.is_active = form.is_active.data

    db.session.commit()

    return point


def delete_point(point):
    db.session.delete(point)
    db.session.commit()