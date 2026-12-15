"""Initialize Deal Watch or adopt an existing pre-Alembic schema."""
import sqlite3
from pathlib import Path

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
SQL = Path(__file__).resolve().parents[2] / "dealwatch"
TABLES = {
    "listings": "id platform sku pincode latest_id latest_steal",
    "observations": "id listing_id title url price_paise source steal seen_at",
    "subscriptions": "listing_id owner target_paise",
    "notifications": "owner price_id target_paise",
}


def sqlite_script(conn, filename):
    # executescript would commit before the Alembic revision is recorded.
    statement = ""
    for line in (SQL / filename).read_text().splitlines(True):
        statement += line
        if sqlite3.complete_statement(statement):
            conn.exec_driver_sql(statement)
            statement = ""
    if statement.strip():
        raise ValueError(f"Incomplete SQL in {filename}")


def upgrade():
    conn = op.get_bind()
    sqlite = conn.dialect.name == "sqlite"
    tables = set(sa.inspect(conn).get_table_names()) - {"alembic_version"}
    if sqlite:
        version = conn.exec_driver_sql("PRAGMA user_version").scalar_one()
        if version == 0 and (not tables or tables == {"prices", "watches", "alerts"}):
            sqlite_script(conn, "legacy.sql")
            sqlite_script(conn, "v1.sql")
        elif version != 1:
            raise RuntimeError("Unrecognized SQLite schema or version")
        trigger = """SELECT 1 FROM sqlite_master WHERE type='trigger'
                     AND name='publish_price' AND tbl_name='observations'"""
    else:
        if not tables.intersection(TABLES):
            # The original standalone script wraps itself in a transaction.
            sql = (SQL / "postgres.sql").read_text().strip()
            conn.exec_driver_sql(sql.removeprefix("BEGIN;").removesuffix("COMMIT;"))
        trigger = """SELECT 1 FROM pg_trigger WHERE tgname='publish_price'
                     AND tgrelid='observations'::regclass AND tgenabled <> 'D'"""

    inspector = sa.inspect(conn)
    for table, names in TABLES.items():
        if not inspector.has_table(table) or not set(names.split()).issubset(
                column["name"] for column in inspector.get_columns(table)):
            raise RuntimeError(f"Incompatible baseline table: {table}")
    if not conn.exec_driver_sql(trigger).first():
        raise RuntimeError("Missing publish_price trigger")


def downgrade():
    raise RuntimeError("0001 is the existing data baseline. Restore a backup to go earlier.")
