# Deal Watch

Local Python 3.10+ prototype for community deals and automated price feeds.
Single shared watchlist, no authentication. Keep it on localhost. Prices and
links are unverified and may be stale. No retailer APIs or paid services.

## Run

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
python -m uvicorn main:app
```

Open http://127.0.0.1:8000/docs to try the API. The default database is deals.db.

1. Use PUT /watches with the following body.

```json
{"platform":"shop","sku":"tea","pincode":"560001","target_paise":5000}
```

2. Use POST /deals to report a ₹45 offer.

```json
{"platform":"shop","sku":"tea","pincode":"560001","title":"Tea","url":"https://example.org/tea","price_paise":4500}
```

3. Check GET /deals and GET /alerts. Poll /alerts?after_id=1 to skip the first
price record. Use the last returned id as the next cursor.

## Simulated feed

In a second terminal run these commands from the project directory.

```sh
.venv/bin/python demo.py
DEAL_DB=demo.db .venv/bin/python -m uvicorn main:app --port 8001
```

Visit http://127.0.0.1:8001/deals?steals_only=true for the ₹280 coffee deal.
Each replay appends a new price cycle. This is a manual simulation.

## Processing rules

Both inputs call ingest(). A SQLite write transaction serializes observations
and saves any alert alongside the price. The listing key combines platform,
SKU and PIN code. Consecutive identical prices are ignored, including metadata
changes. The feed shows the latest observation per listing, up to 100.
A steal requires a price at least 20% below the median of the previous five
recorded prices. Watches apply to future price changes. The first qualifying
price triggers an alert, then the price must rise above target to rearm it.

## Backend architecture

Deal Watch runs as a modular monolith. Both input channels share the same
transaction and pricing rules. A new platform adapter should validate each
record as a Submission and call ingest(item, source) with a stable source name.

| Module | Responsibility |
| --- | --- |
| main.py | HTTP routes, pagination and the shared local account |
| demo.py | Simulated feed adapter |
| dealwatch/models.py | Input validation and normalization |
| dealwatch/ingestion.py | Deduplication, pricing rules and transaction boundary |
| dealwatch/store.py | Listing lookup, price history, feed, subscriptions and alert queries |
| dealwatch/db.py | Connections, foreign keys and versioned migration |

### Storage model

See [the schema and migration](dealwatch/v1.sql).

```mermaid
erDiagram
    LISTINGS ||--o{ OBSERVATIONS : records
    LISTINGS ||--o{ SUBSCRIPTIONS : attracts
    OBSERVATIONS ||--o{ NOTIFICATIONS : triggers
```

- A listing is unique by platform, SKU and PIN code. A watch can create a
  listing before its first price. Each observation preserves the title,
  link, source and timestamp at submission.
- The unique (listing_id, id) index supports reading the last five prices.
  A trigger updates the latest price pointer and steal flag in the same
  transaction. The composite foreign key keeps the pointer on the same listing.
- The feed indexes cover global and PIN-specific ordering, with partial
  indexes for steals. Request /deals?limit=20 and pass the last id as
  before_id on the next page. This is a live feed. Refresh page one to see
  listings that changed during pagination.
- One subscription per owner and listing. Each alert snapshots the target
  and is unique by owner and observation. The API uses a shared local owner.
  Authenticated identities must be connected before exposing personal data.

### Upgrading and scaling

Stop older processes and back up the database before upgrading. On first
database access, unversioned files migrate to version 1 in a transaction.
The migration preserves IDs, historical prices, watches and alerts. A failure
rolls back the changes. Older code cannot read the upgraded tables.

SQLite serializes writers. BEGIN IMMEDIATE protects the read-check-write
sequence across concurrent submissions. Monitor write latency and lock errors
as ingestion grows. If contention becomes sustained, move the store to
PostgreSQL and lock the relevant listing row during ingestion. For large
subscriber counts, move notification delivery to workers with a transactional
outbox and idempotent retries.
