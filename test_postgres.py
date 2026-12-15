"""Optional integration tests. PG* must point to a development server."""
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import test_api
import test_storage
from alembic import command
from dealwatch.db import migration_config, postgres_engine
from test_migrations import MigrationChecks


@unittest.skipUnless(os.getenv("TEST_POSTGRES") == "1", "set TEST_POSTGRES=1")
class PostgresTests(MigrationChecks, unittest.TestCase):
    def setUp(self):
        import psycopg
        from fastapi.testclient import TestClient
        from main import app

        schema = "test_" + uuid4().hex
        db = psycopg.connect(autocommit=True)
        self.addCleanup(db.close)
        db.execute(f"CREATE SCHEMA {schema}")
        self.addCleanup(db.execute, f"DROP SCHEMA {schema} CASCADE")
        db.execute(f"SET search_path TO {schema}")
        self.raw = db
        env = patch.dict(os.environ, DEAL_BACKEND="postgres",
                         PGOPTIONS=f"-c search_path={schema}")
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(postgres_engine().dispose)
        if self._testMethodName != "test_adopt_existing":
            command.upgrade(migration_config(), "head")
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.key = dict(platform="shop", sku="tea", pincode="560001")
        self.item = test_storage.Submission(**self.key, title="Tea", price_paise=400,
                                            url="https://example.org")

    def test_adopt_existing(self):
        self.raw.execute(Path("dealwatch/postgres.sql").read_text())
        self.post(500)
        command.upgrade(migration_config(), "head")
        self.assertEqual(self.client.get("/deals").json()[0]["price_paise"], 500)

    post = test_api.DealTests.post
    test_alert_crossings = test_api.DealTests.test_alert_crossings
    test_demo = test_api.DealTests.test_demo
    test_concurrent_duplicates_and_owners = test_storage.StorageTests.test_concurrent_duplicates_and_owners
    test_pagination = test_storage.StorageTests.test_pagination
    test_transaction_rollback = test_storage.StorageTests.test_transaction_rollback
