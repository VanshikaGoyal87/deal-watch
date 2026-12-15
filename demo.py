"""Replay a synthetic platform feed into an isolated demo database."""
import os
from dealwatch.models import Submission, Watch
from dealwatch.ingestion import ingest
from dealwatch.store import track


def replay():
    listing = dict(platform="demo", sku="coffee-200g", pincode="560001")
    track(Watch(**listing, target_paise=30000))
    for price in (40000, 41000, 39000, 40500, 40000, 28000):
        yield ingest(Submission(**listing, title="Coffee 200g",
                                url="https://example.org/coffee",
                                price_paise=price), "simulated")


if __name__ == "__main__":
    os.environ["DEAL_BACKEND"] = "sqlite"
    os.environ["DEAL_DB"] = "demo.db"
    for result in replay():
        print(result)
