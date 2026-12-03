"""AyurSetu web server.

    uvicorn app.main:app --reload            # http://localhost:8000
    API docs (OpenAPI / Swagger):             http://localhost:8000/docs
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any, Optional

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import service
from .config import ROOT
from .pipeline import get_pipeline

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
FRONTEND = ROOT / "frontend"


@asynccontextmanager
async def lifespan(_: FastAPI):
    from ingest.build_index import ensure_db

    ensure_db()          # create + seed the database on first run
    get_pipeline()       # build BM25, load vectors, prepare the model backend
    yield


app = FastAPI(
    title="AyurSetu API",
    version="1.0.0",
    description="Disease-wise and formulation-wise classical Ayurveda reference platform. "
                "Retrieval-grounded answers with exact Samhita / Sthana / Adhyaya / Shloka citations, "
                "powered by AyurParam.",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def _wrap(fn, *args, **kwargs) -> Any:
    try:
        return fn(*args, **kwargs)
    except service.NotFound as e:
        raise HTTPException(404, f"Not found: {e}")
    except service.Forbidden as e:
        raise HTTPException(403, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))


class AskRequest(BaseModel):
    query: str = Field(..., examples=["What is the Chikitsa Siddhanta of Pandu Roga?"])


@app.get("/api/health", tags=["system"])
def health():
    return _wrap(service.health)


@app.get("/api/texts", tags=["library"])
def texts():
    return _wrap(service.texts)


@app.get("/api/diseases", tags=["library"])
def diseases():
    return _wrap(service.diseases)


@app.get("/api/diseases/{disease_id}", tags=["library"])
def disease(disease_id: str):
    return _wrap(service.disease, disease_id)


@app.get("/api/diseases/{disease_id}/formulations", tags=["library"])
def disease_formulations(disease_id: str):
    """Formulations each Acharya's book gives for one disease, with the verses they are in."""
    return _wrap(service.disease_formulations, disease_id)


@app.get("/api/diseases/{disease_id}/chikitsa", tags=["library"])
def disease_chikitsa(disease_id: str):
    """Chikitsa of one disease, Acharya-wise: chapters, treatment by part (quoted from the books), formulations."""
    return _wrap(service.disease_chikitsa, disease_id)


@app.get("/api/chikitsa", tags=["library"])
def chikitsa_search(q: str = Query(..., min_length=1)):
    """Type a disease in any spelling; returns its Acharya-wise Chikitsa report."""
    return _wrap(service.chikitsa_search, q)


@app.get("/api/formulations/search", tags=["library"])
def formulation_search(q: str = Query(..., min_length=1), limit: int = Query(12, ge=1, le=50)):
    """Find a formulation by name (Devanagari or roman, any spelling): which Acharyas give it, for which diseases."""
    return _wrap(service.formulation_search, q, limit)


@app.get("/api/yogas", tags=["library"])
def yogas():
    return _wrap(service.yogas)


@app.get("/api/yogas/{yoga_id}", tags=["library"])
def yoga(yoga_id: str):
    return _wrap(service.yoga, yoga_id)


@app.get("/api/passages/{passage_id}", tags=["library"])
def passage(passage_id: str):
    return _wrap(service.passage, passage_id)


@app.get("/api/search", tags=["assistant"])
def search(q: str = Query(..., min_length=1), k: int = Query(10, ge=1, le=50)):
    return _wrap(service.search, q, k)


@app.post("/api/ask", tags=["assistant"])
def ask(req: AskRequest):
    return _wrap(service.ask, req.query)


@app.post("/api/admin/reload", tags=["system"])
def reload(x_admin_token: Optional[str] = Header(None)):
    return _wrap(service.reload, x_admin_token)


app.mount("/static", StaticFiles(directory=FRONTEND), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(FRONTEND / "index.html")
