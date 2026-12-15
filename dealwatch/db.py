import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path


def migrate(db):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version == 1:
        return
    if version != 0:
        raise RuntimeError(f"Unsupported database version {version}")
    # Execute complete statements individually: executescript implicitly commits.
    db.execute("BEGIN IMMEDIATE")
    with db:
        if db.execute("PRAGMA user_version").fetchone()[0] == 1:
            return
        for name in ("legacy.sql", "v1.sql"):
            statement = ""
            for line in Path(__file__).with_name(name).read_text().splitlines(True):
                statement += line
                if sqlite3.complete_statement(statement):
                    db.execute(statement)
                    statement = ""
            if statement.strip():
                raise ValueError(f"Incomplete SQL in {name}")


class Postgres:
    """Adapt the store's positional SQL parameters to psycopg."""
    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, params=()):
        return self.connection.execute(sql.replace("?", "%s"), params)


@contextmanager
def database(write=False):
    backend = os.getenv("DEAL_BACKEND", "sqlite")
    if backend == "postgres":
        import psycopg
        from psycopg.rows import dict_row

        with psycopg.connect(row_factory=dict_row, connect_timeout=5) as connection:
            yield Postgres(connection)
        return
    if backend != "sqlite":
        raise ValueError(f"Unknown DEAL_BACKEND: {backend}")
    with closing(sqlite3.connect(os.getenv("DEAL_DB", "deals.db"))) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        migrate(db)
        with db:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
