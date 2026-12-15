import os
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from main import app
from demo import replay


class DealTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, DEAL_BACKEND="sqlite", DEAL_DB=directory.name + "/test.db")
        env.start()
        self.addCleanup(env.stop)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.key = dict(platform="shop", sku="tea", pincode="560001")

    def post(self, price, **changes):
        data = dict(**self.key, title="Tea", price_paise=price, url="https://example.org")
        return self.client.post("/deals", json={**data, **changes})

    def test_alert_crossings(self):
        self.client.put("/watches", json=dict(**self.key, target_paise=500))
        self.post(400, pincode="110001")
        self.post(600)
        self.post(500)
        self.assertTrue(self.post(500).json()["duplicate"])
        self.post(300)
        self.post(550)
        self.post(450)
        alerts = self.client.get("/alerts").json()
        self.assertEqual([a["price_paise"] for a in alerts], [500, 450])
        self.assertEqual(self.client.get("/alerts?after_id=3").json(), alerts[1:])
        self.assertEqual(len(self.client.get("/deals?pincode=560001").json()), 1)

    def test_demo(self):
        list(replay())
        deals = self.client.get("/deals?steals_only=true").json()
        self.assertEqual([d["price_paise"] for d in deals], [28000])
        self.assertEqual(self.client.get("/alerts").json()[0]["source"], "simulated")

    def test_validation(self):
        self.assertEqual(self.post(-1).status_code, 422)
        self.assertEqual(self.post(100, url="javascript:bad").status_code, 422)
        self.assertEqual(self.post(100, pincode="abc").status_code, 422)
