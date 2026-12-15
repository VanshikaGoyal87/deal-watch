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


@contextmanager
def database(write=False):
    with closing(sqlite3.connect(os.getenv("DEAL_DB", "deals.db"))) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        migrate(db)
        with db:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
