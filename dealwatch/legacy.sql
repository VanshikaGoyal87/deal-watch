
CREATE TABLE IF NOT EXISTS prices(
    id INTEGER PRIMARY KEY, platform TEXT, sku TEXT, pincode TEXT,
    title TEXT, url TEXT, price_paise INTEGER, source TEXT,
    steal INTEGER, seen_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS history ON prices(platform,sku,pincode,id);
CREATE TABLE IF NOT EXISTS watches(
    platform TEXT, sku TEXT, pincode TEXT, target_paise INTEGER,
    PRIMARY KEY(platform,sku,pincode));
CREATE TABLE IF NOT EXISTS alerts(
    price_id INTEGER PRIMARY KEY, target_paise INTEGER);
