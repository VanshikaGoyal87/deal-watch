from .db import Postgres, database

FIELDS = """p.id, l.platform, l.sku, l.pincode, p.title, p.url,
            p.price_paise, p.source, p.steal, p.seen_at"""


def listing_id(db, item):
    key = (item.platform, item.sku, item.pincode)
    db.execute("""INSERT INTO listings(platform,sku,pincode) VALUES(?,?,?)
                  ON CONFLICT(platform,sku,pincode) DO NOTHING""", key)
    sql = "SELECT id FROM listings WHERE platform=? AND sku=? AND pincode=?"
    if isinstance(db, Postgres):
        # Serialize price changes and watch updates only for this listing.
        sql += " FOR UPDATE"
    return db.execute(sql, key).fetchone()["id"]


def recent_prices(db, lid):
    return db.execute("""SELECT id, price_paise FROM observations
                         WHERE listing_id=? ORDER BY id DESC LIMIT 5""", (lid,)).fetchall()


def record(db, lid, item, source, steal, previous):
    pid = db.execute("""
        INSERT INTO observations(listing_id,title,url,price_paise,source,steal)
        VALUES(?,?,?,?,?,?) RETURNING id""",
        (lid, item.title, str(item.url), item.price_paise, source, int(steal))).fetchone()["id"]
    db.execute("""
        INSERT INTO notifications(owner,price_id,target_paise)
        SELECT owner, ?, target_paise FROM subscriptions
        WHERE listing_id=? AND target_paise>=? AND (CAST(? AS BIGINT) IS NULL OR target_paise<?)
        """, (pid, lid, item.price_paise, previous, previous))
    return pid


def feed(pincode, steals_only, before_id, limit):
    sql = f"""SELECT {FIELDS} FROM listings l JOIN observations p ON p.id=l.latest_id
              WHERE l.latest_id IS NOT NULL"""
    args = []
    if pincode is not None:
        sql += " AND l.pincode=?"
        args.append(pincode)
    if steals_only:
        sql += " AND l.latest_steal=1"
    if before_id is not None:
        sql += " AND l.latest_id<?"
        args.append(before_id)
    with database() as db:
        rows = db.execute(sql + " ORDER BY l.latest_id DESC LIMIT ?", (*args, limit))
        return [dict(row) for row in rows]


def track(watch, owner="local"):
    with database(write=True) as db:
        db.execute("""INSERT INTO subscriptions(listing_id,owner,target_paise) VALUES(?,?,?)
                      ON CONFLICT(listing_id,owner) DO UPDATE SET target_paise=excluded.target_paise""",
                   (listing_id(db, watch), owner, watch.target_paise))
    return watch


def watches(owner="local"):
    with database() as db:
        rows = db.execute("""SELECT platform, sku, pincode, target_paise
                             FROM subscriptions s JOIN listings l ON l.id=s.listing_id
                             WHERE s.owner=?""", (owner,))
        return [dict(row) for row in rows]


def alerts(after_id, owner="local"):
    with database() as db:
        rows = db.execute(f"""
            SELECT {FIELDS}, n.target_paise FROM notifications n
            JOIN observations p ON p.id=n.price_id JOIN listings l ON l.id=p.listing_id
            WHERE n.owner=? AND n.price_id>? ORDER BY n.price_id LIMIT 100""", (owner, after_id))
        return [dict(row) for row in rows]
