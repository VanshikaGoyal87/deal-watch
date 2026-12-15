import os
import sqlite3
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool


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


@lru_cache(maxsize=8)
def sqlite_engine(path):
    engine = create_engine(URL.create("sqlite", database=path), poolclass=NullPool)

    @event.listens_for(engine, "connect")
    def prepare(connection, _):
        try:
            connection.execute("PRAGMA foreign_keys=ON")
            migrate(connection)
        except Exception:
            connection.close()
            raise

    return engine


@lru_cache(maxsize=1)
def postgres_engine():
    # psycopg reads the standard PG* settings when opening a connection.
    return create_engine("postgresql+psycopg://", pool_pre_ping=True,
                         connect_args={"connect_timeout": 5})


@contextmanager
def database(write=False):
    backend = os.getenv("DEAL_BACKEND", "sqlite")
    if backend == "sqlite":
        engine = sqlite_engine(os.getenv("DEAL_DB", "deals.db"))
    elif backend == "postgres":
        engine = postgres_engine()
    else:
        raise ValueError(f"Unknown DEAL_BACKEND: {backend}")

    with Session(engine) as session, session.begin():
        if write and backend == "sqlite":
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        yield session
