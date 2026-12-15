# Deal Watch

Local Python 3.10+ prototype for community deals and automated price feeds.
Single shared watchlist, no authentication. Keep it on localhost. Prices and
links are unverified and may be stale. No retailer APIs or paid services.

## Run with Docker Compose and PostgreSQL 16

Install Docker with Compose v2. From the repository root, copy the example
once and replace the development password in .env before the first start.

```sh
cp .env.example .env
docker compose up --build
```

Open [Swagger UI](http://127.0.0.1:8000/docs). If the SQLite API is already
running on port 8000, set APP_PORT=8080 in .env and open port 8080 instead.
Only the API is published, on loopback. PostgreSQL stays on the Compose network.
The development API uses the database bootstrap role. Use a restricted role
and separate migration credentials before deploying.

The API container waits for PostgreSQL, then runs Alembic before starting
Uvicorn. This works for both new and existing volumes. No sample records or
SQLite files are imported. Run `docker compose down` to retain the volume
when stopping. Changing .env does not rotate an existing database password.

## Run with SQLite without Docker

Use Python 3.10+ with SQLite 3.35+ for INSERT RETURNING.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest -v
python -m uvicorn main:app
```

SQLite defaults to deals.db. The demo CLI always uses demo.db.

## Try the API

Open http://127.0.0.1:8000/docs. The following optional requests write records.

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
| dealwatch/models.py | Pydantic input validation and normalization |
| dealwatch/orm.py | SQLAlchemy mappings for all four tables |
| dealwatch/ingestion.py | Deduplication, pricing rules and transaction boundary |
| dealwatch/store.py | Listing lookup, price history, feed, subscriptions and alert queries |
| dealwatch/db.py | SQLAlchemy engines, session scope and SQLite startup |
| migrations/versions/ | Ordered Alembic schema revisions for both databases |

### SQLAlchemy sessions

Each operation uses a short-lived SQLAlchemy 2 session. For example,
`ingest()` opens one write transaction, locks the listing, checks recent
prices and adds an observation. A flush obtains its ID so a single
INSERT SELECT can create alerts for all matching subscribers. Exiting
the context commits everything on success or rolls it back on failure.

The PostgreSQL engine pools connections and checks them before reuse.
SQLite opens a connection per session. Database settings are process-wide,
so restart the API after changing them.

### Storage model

See [ORM mappings](dealwatch/orm.py) and [Alembic revisions](migrations/versions/).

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

### Database migrations

Stop older processes and back up existing data before upgrading.
Revision `0001` initializes empty databases, upgrades legacy SQLite files
and adopts the original four-table schema. The original SQL files are
part of this revision and must stay unchanged. Revision `0002` adds an
index on listing and target price for matching watch alerts.

Run these commands from the project root with the virtual environment active.
They use SQLite by default (`DEAL_DB` selects the file). To target PostgreSQL,
set `DEAL_BACKEND=postgres` and the same PG* variables as the application.
For the running Docker setup, prefix commands with `docker compose exec api`.

```sh
python -m alembic current
python -m alembic history
python -m alembic upgrade head
python -m alembic check
```

The SQLite app upgrades on first database access per process. Docker upgrades
at API startup. For a standalone PostgreSQL server, run the upgrade explicitly.
To roll back the index with the app stopped, run
`python -m alembic downgrade 0001` against the selected database.
The baseline refuses further downgrade to protect existing records.

After editing the ORM, generate a new revision on a development database
with `python -m alembic revision --autogenerate -m "describe change"`.
Review the generated operations, especially triggers and SQLite table
rebuilds. Test upgrade and downgrade on both backends before committing.

### Concurrency and testing

SQLite serializes writers using BEGIN IMMEDIATE. PostgreSQL locks the
individual listing with SELECT FOR UPDATE before checking the latest price
or updating a subscription. This allows different listings to change concurrently.
Both backends commit a price and its alerts together.

The default test run uses temporary SQLite files. For PostgreSQL integration
tests, install requirements.txt and set PGHOST, PGDATABASE, PGUSER and
PGPASSWORD for a development server that permits schema creation. Run
`TEST_POSTGRES=1 python -m unittest -v`. Each PostgreSQL test creates a
unique schema and drops it on completion. The Compose database is not
exposed on the host by default.
