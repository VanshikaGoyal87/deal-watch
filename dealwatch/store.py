from sqlalchemy import insert, literal, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from .db import database
from .orm import Listing, Notification, Observation, Subscription

FIELDS = (
    Observation.id, Listing.platform, Listing.sku, Listing.pincode,
    Observation.title, Observation.url, Observation.price_paise,
    Observation.source, Observation.steal, Observation.seen_at,
)


def listing_id(db: Session, item):
    key = dict(platform=item.platform, sku=item.sku, pincode=item.pincode)
    dialect_insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    db.execute(dialect_insert(Listing).values(**key).on_conflict_do_nothing(
        index_elements=[Listing.platform, Listing.sku, Listing.pincode]))
    # SQLite already holds a write lock and omits FOR UPDATE.
    return db.scalars(select(Listing.id).filter_by(**key).with_for_update()).one()


def recent_prices(db: Session, lid):
    stmt = (select(Observation.id, Observation.price_paise)
            .where(Observation.listing_id == lid)
            .order_by(Observation.id.desc()).limit(5))
    return db.execute(stmt).mappings().all()


def record(db: Session, lid, item, source, steal, previous):
    price = Observation(listing_id=lid, title=item.title, url=str(item.url),
                        price_paise=item.price_paise, source=source, steal=int(steal))
    db.add(price)
    db.flush()  # Obtain the generated ID without committing the transaction.
    matches = select(Subscription.owner, literal(price.id), Subscription.target_paise).where(
        Subscription.listing_id == lid, Subscription.target_paise >= item.price_paise)
    if previous is not None:
        matches = matches.where(Subscription.target_paise < previous)
    db.execute(insert(Notification).from_select(["owner", "price_id", "target_paise"], matches))
    return price.id


def _rows(stmt):
    with database() as db:
        return [dict(row) for row in db.execute(stmt).mappings()]


def feed(pincode, steals_only, before_id, limit):
    stmt = (select(*FIELDS).select_from(Listing)
            .join(Observation, Observation.id == Listing.latest_id)
            .where(Listing.latest_id.is_not(None)))
    if pincode is not None:
        stmt = stmt.where(Listing.pincode == pincode)
    if steals_only:
        stmt = stmt.where(Listing.latest_steal == 1)
    if before_id is not None:
        stmt = stmt.where(Listing.latest_id < before_id)
    return _rows(stmt.order_by(Listing.latest_id.desc()).limit(limit))


def track(watch, owner="local"):
    with database(write=True) as db:
        lid = listing_id(db, watch)
        db.merge(Subscription(listing_id=lid, owner=owner, target_paise=watch.target_paise))
    return watch


def watches(owner="local"):
    stmt = (select(Listing.platform, Listing.sku, Listing.pincode, Subscription.target_paise)
            .join(Subscription, Subscription.listing_id == Listing.id)
            .where(Subscription.owner == owner))
    return _rows(stmt)


def alerts(after_id, owner="local"):
    stmt = (select(*FIELDS, Notification.target_paise).select_from(Notification)
            .join(Observation, Observation.id == Notification.price_id)
            .join(Listing, Listing.id == Observation.listing_id)
            .where(Notification.owner == owner, Notification.price_id > after_id)
            .order_by(Notification.price_id).limit(100))
    return _rows(stmt)
