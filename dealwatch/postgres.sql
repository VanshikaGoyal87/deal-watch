BEGIN;
CREATE TABLE listings (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    platform TEXT NOT NULL,
    sku TEXT NOT NULL,
    pincode TEXT NOT NULL,
    latest_id BIGINT,
    latest_steal BIGINT NOT NULL DEFAULT 0 CHECK(latest_steal IN (0,1)),
    UNIQUE(platform, sku, pincode)
);

CREATE TABLE observations (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    listing_id BIGINT NOT NULL REFERENCES listings(id),
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    price_paise BIGINT NOT NULL CHECK(price_paise > 0),
    source TEXT NOT NULL,
    steal BIGINT NOT NULL CHECK(steal IN (0,1)),
    seen_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(listing_id, id)
);

CREATE TABLE subscriptions (
    listing_id BIGINT NOT NULL REFERENCES listings(id),
    owner TEXT NOT NULL,
    target_paise BIGINT NOT NULL CHECK(target_paise > 0),
    PRIMARY KEY(listing_id, owner)
);
CREATE INDEX owner_watches ON subscriptions(owner, listing_id);

CREATE TABLE notifications (
    owner TEXT NOT NULL,
    price_id BIGINT NOT NULL REFERENCES observations(id),
    target_paise BIGINT NOT NULL CHECK(target_paise > 0),
    PRIMARY KEY(owner, price_id)
);

CREATE INDEX feed ON listings(latest_id) WHERE latest_id IS NOT NULL;
CREATE INDEX local_feed ON listings(pincode, latest_id) WHERE latest_id IS NOT NULL;
CREATE INDEX steals ON listings(latest_id) WHERE latest_steal=1;
CREATE INDEX local_steals ON listings(pincode, latest_id) WHERE latest_steal=1;

ALTER TABLE listings ADD FOREIGN KEY(id, latest_id)
    REFERENCES observations(listing_id, id);

CREATE FUNCTION publish_price() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    UPDATE listings SET latest_id=NEW.id, latest_steal=NEW.steal
    WHERE id=NEW.listing_id AND (latest_id IS NULL OR latest_id < NEW.id);
    RETURN NEW;
END;
$$;

CREATE TRIGGER publish_price AFTER INSERT ON observations
FOR EACH ROW EXECUTE FUNCTION publish_price();
COMMIT;
