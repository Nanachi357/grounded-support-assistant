from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

from .agent import RuntimeUnavailable, assist
from .contracts import Question
from .data import ROOT, Store
from .evaluation import local_config, utc
import os

app = FastAPI(title="Grounded Support Assistant", version="0.1.0")
store = Store()
PROCESS_CONFIG = dict(configuration=local_config(), pid=os.getpid(), started_utc=utc())


@app.get("/evaluation/config")
def evaluation_config():
    """Actual local API process settings, captured at startup."""
    return PROCESS_CONFIG


@app.get("/", response_class=HTMLResponse)
def index():
    return (ROOT / "support/index.html").read_text(encoding="utf-8")


@app.post("/assist")
async def answer(body: Question):
    try:
        return await assist(body.question, store)
    except RuntimeUnavailable as exc:
        return JSONResponse(status_code=503, content={"error": {"code": exc.code, "message": "Local model unavailable. Please retry or refer to an operator."}})
