import os
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path
from threading import Lock

from alembic import command
from alembic.config import Config

from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool


@lru_cache(maxsize=8)
def sqlite_engine(path):
    engine = create_engine(URL.create("sqlite", database=path), poolclass=NullPool)

    @event.listens_for(engine, "connect")
    def prepare(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    return engine


@lru_cache(maxsize=1)
def postgres_engine():
    # psycopg reads the standard PG* settings when opening a connection.
    return create_engine("postgresql+psycopg://", pool_pre_ping=True,
                         connect_args={"connect_timeout": 5})


def configured_engine():
    backend = os.getenv("DEAL_BACKEND", "sqlite")
    if backend == "sqlite":
        return sqlite_engine(os.getenv("DEAL_DB", "deals.db"))
    if backend == "postgres":
        return postgres_engine()
    raise ValueError(f"Unknown DEAL_BACKEND: {backend}")


def migration_config():
    return Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))


# Alembic's programmatic EnvironmentContext uses module-level proxies.
_migration_lock = Lock()


@lru_cache(maxsize=8)
def _initialize_sqlite(engine):
    config = migration_config()
    config.attributes["engine"] = engine
    command.upgrade(config, "head")


@contextmanager
def database(write=False):
    engine = configured_engine()
    if engine.dialect.name == "sqlite":
        with _migration_lock:
            _initialize_sqlite(engine)

    with Session(engine) as session, session.begin():
        if write and engine.dialect.name == "sqlite":
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        yield session
