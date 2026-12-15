import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from alembic import command
from sqlalchemy import inspect

from dealwatch.db import configured_engine, migration_config


class MigrationChecks:
    def test_round_trip(self):
        config = migration_config()
        engine = configured_engine()
        command.upgrade(config, "head")
        command.check(config)
        with engine.begin() as conn:
            conn.exec_driver_sql("""INSERT INTO listings(platform,sku,pincode)
                                    VALUES('shop','tea','560001')""")
        command.downgrade(config, "0001")
        self.assertNotIn("watch_targets", {
            i["name"] for i in inspect(engine).get_indexes("subscriptions")})
        command.upgrade(config, "head")
        self.assertIn("watch_targets", {
            i["name"] for i in inspect(engine).get_indexes("subscriptions")})
        with engine.connect() as conn:
            self.assertEqual(conn.exec_driver_sql("SELECT sku FROM listings").scalar_one(), "tea")


class SQLiteMigrations(MigrationChecks, unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = directory.name + "/test.db"
        env = patch.dict(os.environ, DEAL_BACKEND="sqlite", DEAL_DB=self.path)
        env.start()
        self.addCleanup(env.stop)

    def test_adopt_existing(self):
        db = sqlite3.connect(self.path)
        self.addCleanup(db.close)
        for script in ("legacy.sql", "v1.sql"):
            db.executescript((Path("dealwatch") / script).read_text())
        db.execute("INSERT INTO listings(platform,sku,pincode) VALUES('shop','tea','560001')")
        db.commit()
        command.upgrade(migration_config(), "head")
        self.assertEqual(db.execute("SELECT sku FROM listings").fetchall(), [("tea",)])
