from fastapi import FastAPI, Query
from fastapi.responses import RedirectResponse

from dealwatch import store
from dealwatch.ingestion import ingest
from dealwatch.models import Submission, Watch

app = FastAPI(title="Deal Watch")


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/docs")


@app.post("/deals")
def submit(item: Submission):
    return ingest(item, "community")


@app.get("/deals")
def feed(pincode: str | None = None, steals_only: bool = False,
         before_id: int | None = Query(None, gt=0, le=2**63-1),
         limit: int = Query(100, ge=1, le=100)):
    return store.feed(pincode, steals_only, before_id, limit)


@app.put("/watches")
def track(watch: Watch):
    return store.track(watch)


@app.get("/watches")
def watches():
    return store.watches()


@app.get("/alerts")
def alerts(after_id: int = Query(0, ge=0, le=2**63-1)):
    return store.alerts(after_id)
