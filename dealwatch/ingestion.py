from . import store
from .db import database
from .models import Submission


def is_steal(price: int, history: list[int]) -> bool:
    return len(history) == 5 and price * 100 <= sorted(history)[2] * 80


def ingest(item: Submission, source: str):
    with database(write=True) as db:
        lid = store.listing_id(db, item)
        recent = store.recent_prices(db, lid)
        history = [row["price_paise"] for row in recent]
        previous = history[0] if history else None
        if previous == item.price_paise:
            return {"id": recent[0]["id"], "duplicate": True}
        steal = is_steal(item.price_paise, history)
        pid = store.record(db, lid, item, source, steal, previous)
        return {"id": pid, "duplicate": False, "steal": steal}
