CREATE TABLE listings (
    id INTEGER PRIMARY KEY,
    platform TEXT NOT NULL,
    sku TEXT NOT NULL,
    pincode TEXT NOT NULL,
    latest_id INTEGER,
    latest_steal INTEGER NOT NULL DEFAULT 0 CHECK(latest_steal IN (0,1)),
    UNIQUE(platform, sku, pincode),
    FOREIGN KEY(id, latest_id) REFERENCES observations(listing_id, id)
);

CREATE TABLE observations (
    id INTEGER PRIMARY KEY,
    listing_id INTEGER NOT NULL REFERENCES listings(id),
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    price_paise INTEGER NOT NULL CHECK(price_paise > 0),
    source TEXT NOT NULL,
    steal INTEGER NOT NULL CHECK(steal IN (0,1)),
    seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(listing_id, id)
);

CREATE TABLE subscriptions (
    listing_id INTEGER NOT NULL REFERENCES listings(id),
    owner TEXT NOT NULL,
    target_paise INTEGER NOT NULL CHECK(target_paise > 0),
    PRIMARY KEY(listing_id, owner)
);
CREATE INDEX owner_watches ON subscriptions(owner, listing_id);

CREATE TABLE notifications (
    owner TEXT NOT NULL,
    price_id INTEGER NOT NULL REFERENCES observations(id),
    target_paise INTEGER NOT NULL CHECK(target_paise > 0),
    PRIMARY KEY(owner, price_id)
);

INSERT INTO listings(platform, sku, pincode)
SELECT platform, sku, pincode FROM prices
UNION SELECT platform, sku, pincode FROM watches;

INSERT INTO observations
SELECT p.id, l.id, title, url, price_paise, source, steal, seen_at
FROM prices p JOIN listings l USING(platform, sku, pincode);

UPDATE listings SET (latest_id, latest_steal) = (
    SELECT id, steal FROM observations WHERE listing_id=listings.id
    ORDER BY id DESC LIMIT 1
) WHERE EXISTS (SELECT 1 FROM observations WHERE listing_id=listings.id);

INSERT INTO subscriptions
SELECT l.id, 'local', target_paise FROM watches JOIN listings l USING(platform, sku, pincode);
INSERT INTO notifications SELECT 'local', price_id, target_paise FROM alerts;

DROP TABLE alerts;
DROP TABLE watches;
DROP TABLE prices;

CREATE INDEX feed ON listings(latest_id) WHERE latest_id IS NOT NULL;
CREATE INDEX local_feed ON listings(pincode, latest_id) WHERE latest_id IS NOT NULL;
CREATE INDEX steals ON listings(latest_id) WHERE latest_steal=1;
CREATE INDEX local_steals ON listings(pincode, latest_id) WHERE latest_steal=1;

CREATE TRIGGER publish_price AFTER INSERT ON observations
BEGIN
    UPDATE listings SET latest_id=NEW.id, latest_steal=NEW.steal
    WHERE id=NEW.listing_id AND (latest_id IS NULL OR latest_id < NEW.id);
END;
PRAGMA user_version=1;
