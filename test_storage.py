import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from dealwatch import store
from dealwatch.db import database
from dealwatch.ingestion import ingest
from dealwatch.models import Submission, Watch


class StorageTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = directory.name + "/test.db"
        env = patch.dict(os.environ, DEAL_BACKEND="sqlite", DEAL_DB=self.path)
        env.start()
        self.addCleanup(env.stop)
        self.item = Submission(platform="shop", sku="tea", pincode="560001",
                               title="Tea", price_paise=400, url="https://example.org")

    def legacy(self, price_id):
        db = sqlite3.connect(self.path)
        try:
            db.executescript(Path("dealwatch/legacy.sql").read_text())
            db.executescript("""
                INSERT INTO prices VALUES
                (1,'shop','tea','560001','Tea','https://example.org',500,'community',0,'old'),
                (3,'shop','tea','560001','Tea','https://example.org',300,'community',1,'new');
                INSERT INTO watches VALUES ('shop','milk','560001',500);
            """)
            db.execute("INSERT INTO alerts VALUES(?,500)", (price_id,))
            db.commit()
        finally:
            db.close()

    def test_upgrade(self):
        self.legacy(1)
        self.assertEqual(store.alerts(0)[0]["seen_at"], "old")
        self.assertEqual(store.watches()[0]["sku"], "milk")
        self.assertEqual(store.feed("560001", True, None, 10)[0]["id"], 3)
        self.assertEqual(ingest(self.item, "community")["id"], 4)
        self.assertFalse(store.feed(None, True, None, 10))
        with database() as db:
            self.assertFalse(db.execute(text("PRAGMA foreign_key_check")).fetchall())

    def test_failed_upgrade_rolls_back(self):
        self.legacy(99)
        with self.assertRaises(IntegrityError):
            store.alerts(0)
        db = sqlite3.connect(self.path)
        self.addCleanup(db.close)
        self.assertEqual(db.execute("SELECT count(*) FROM prices").fetchone()[0], 2)
        self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 0)

    def test_concurrent_duplicates_and_owners(self):
        for owner, target in [("a", 500), ("b", 400), ("c", 300)]:
            store.track(Watch(platform="shop", sku="tea", pincode="560001",
                              target_paise=target), owner)
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda _: ingest(self.item, "community"), range(8)))
        self.assertEqual(sum(not r["duplicate"] for r in results), 1)
        self.assertEqual([len(store.alerts(0, user)) for user in "abc"], [1, 1, 0])
        self.assertFalse(store.alerts(0))

    def test_pagination(self):
        for sku in ("tea", "coffee", "milk"):
            ingest(self.item.model_copy(update={"sku": sku}), "community")
        page = store.feed(None, False, None, 2)
        self.assertEqual([d["id"] for d in page], [3, 2])
        self.assertEqual(store.feed(None, False, page[-1]["id"], 2)[0]["id"], 1)

    def test_transaction_rollback(self):
        watch = Watch(platform="shop", sku="tea", pincode="560001", target_paise=300)
        store.track(watch)
        store.track(watch.model_copy(update={"target_paise": 500}))
        self.assertEqual([w["target_paise"] for w in store.watches()], [500])
        with self.assertRaisesRegex(RuntimeError, "abort"):
            with database(write=True) as session:
                lid = store.listing_id(session, self.item)
                store.record(session, lid, self.item, "community", False, None)
                raise RuntimeError("abort")
        self.assertFalse(store.alerts(0))
        self.assertFalse(store.feed(None, False, None, 10))
        self.assertFalse(ingest(self.item, "community")["duplicate"])
        self.assertEqual(len(store.alerts(0)), 1)
