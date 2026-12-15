"""SQLAlchemy mappings for the existing SQLite and PostgreSQL schemas."""
from datetime import datetime

from sqlalchemy import (
    BigInteger, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint,
    Identity, Index, Integer, Text, UniqueConstraint, text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

number = BigInteger().with_variant(Integer(), "sqlite")


class Base(DeclarativeBase):
    pass


class Listing(Base):
    __tablename__ = "listings"

    id: Mapped[int] = mapped_column(number, Identity(always=True), primary_key=True)
    platform: Mapped[str] = mapped_column(Text)
    sku: Mapped[str] = mapped_column(Text)
    pincode: Mapped[str] = mapped_column(Text)
    latest_id: Mapped[int | None] = mapped_column(number)
    latest_steal: Mapped[int] = mapped_column(number, server_default="0")

    __table_args__ = (
        UniqueConstraint("platform", "sku", "pincode"),
        CheckConstraint("latest_steal IN (0,1)"),
        ForeignKeyConstraint(["id", "latest_id"], ["observations.listing_id", "observations.id"],
                             name="latest_observation", use_alter=True),
    )


for name, condition in (("feed", Listing.latest_id.is_not(None)),
                        ("steals", Listing.latest_steal == 1)):
    Index(name, Listing.latest_id, sqlite_where=condition, postgresql_where=condition)
    Index("local_" + name, Listing.pincode, Listing.latest_id,
          sqlite_where=condition, postgresql_where=condition)


class Observation(Base):
    __tablename__ = "observations"

    id: Mapped[int] = mapped_column(number, Identity(always=True), primary_key=True)
    listing_id: Mapped[int] = mapped_column(number, ForeignKey("listings.id"))
    title: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    price_paise: Mapped[int] = mapped_column(number)
    source: Mapped[str] = mapped_column(Text)
    steal: Mapped[int] = mapped_column(number)
    seen_at: Mapped[datetime | str] = mapped_column(
        DateTime(timezone=True).with_variant(Text(), "sqlite"),
        server_default=text("CURRENT_TIMESTAMP"),
    )

    __table_args__ = (
        UniqueConstraint("listing_id", "id"),
        CheckConstraint("price_paise > 0"),
        CheckConstraint("steal IN (0,1)"),
    )


class Subscription(Base):
    __tablename__ = "subscriptions"

    listing_id: Mapped[int] = mapped_column(number, ForeignKey("listings.id"), primary_key=True)
    owner: Mapped[str] = mapped_column(Text, primary_key=True)
    target_paise: Mapped[int] = mapped_column(number)

    __table_args__ = (
        CheckConstraint("target_paise > 0"),
        Index("owner_watches", "owner", "listing_id"),
        Index("watch_targets", "listing_id", "target_paise"),
    )


class Notification(Base):
    __tablename__ = "notifications"

    owner: Mapped[str] = mapped_column(Text, primary_key=True)
    price_id: Mapped[int] = mapped_column(number, ForeignKey("observations.id"), primary_key=True)
    target_paise: Mapped[int] = mapped_column(number)

    __table_args__ = (CheckConstraint("target_paise > 0"),)
