"""Run online migrations against the same engine as the application."""
from alembic import context
from sqlalchemy import MetaData

from dealwatch.db import configured_engine
from dealwatch.orm import Base

engine = context.config.attributes.get("engine") or configured_engine()
with engine.begin() as connection:
    sqlite = connection.dialect.name == "sqlite"
    metadata = Base.metadata
    if sqlite:
        # SQLite INTEGER PRIMARY KEY generates IDs without PostgreSQL IDENTITY.
        metadata = MetaData()
        for table in Base.metadata.tables.values():
            copy = table.to_metadata(metadata)
            for column in copy.columns:
                if column.identity is not None:
                    column.identity = None
                    column.server_default = None
                    column.nullable = True  # PRAGMA table_info reports implicit rowids this way.
        # SQLite's driver otherwise defers BEGIN past DDL.
        connection.exec_driver_sql("BEGIN IMMEDIATE")
    else:
        # Serialize simultaneous API starts before reading alembic_version.
        connection.exec_driver_sql("SELECT pg_advisory_xact_lock(718509421)")
    context.configure(connection=connection, target_metadata=metadata,
                      transactional_ddl=True, render_as_batch=sqlite)
    with context.begin_transaction():
        context.run_migrations()
