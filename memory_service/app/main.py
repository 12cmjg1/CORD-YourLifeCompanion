from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .schemas import (
    IngestRequest,
    IngestResponse,
    SearchRequest,
    SearchResponse,
    ProfileResponse,
    UpdateProfileRequest,
    DeleteUserRequest,
    DeleteUserResponse,
    SummariesResponse,
)
from . import db, memory


app = FastAPI(title="memory-service", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_allow_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


@app.on_event("startup")
def startup():
    db.init_db()
    memory.start_summary_scheduler()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/memory/ingest", response_model=IngestResponse)
def ingest(req: IngestRequest):
    try:
        result = memory.ingest_text(
            user_id=req.user_id,
            text=req.text,
            source=req.source,
            timestamp=req.timestamp,
        )
        return result
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/memory/search", response_model=SearchResponse)
def search(req: SearchRequest):
    k = req.k or settings.top_k
    results = memory.search_memory(req.user_id, req.query, k)
    return {"results": results}


@app.get("/memory/profile", response_model=ProfileResponse)
def profile(user_id: str):
    data = db.get_profile(user_id)
    return {"user_id": user_id, "profile": data}


@app.post("/memory/update")
def update_profile(req: UpdateProfileRequest):
    existing = db.get_profile(req.user_id)
    updated = dict(existing)
    updated.update(req.profile_patch)
    db.upsert_profile(req.user_id, updated)
    return {"status": "ok", "user_id": req.user_id, "profile": updated}


@app.post("/memory/delete_user", response_model=DeleteUserResponse)
def delete_user(req: DeleteUserRequest):
    try:
        result = memory.delete_user_data(req.user_id)
        return {"status": "ok", **result}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/memory/summaries", response_model=SummariesResponse)
def summaries(user_id: str, limit: int = 4):
    data = memory.get_summaries(user_id, limit=limit)
    return {"user_id": user_id, "summaries": data}
