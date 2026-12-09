from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import json
import logging
from time import perf_counter
from uuid import uuid4

from app.profiling import begin_profile, end_profile, get_profile_data

from app.api.routes import router

app = FastAPI(
    title="Local RAG API",
    description="REST API for the local Ollama-powered RAG system.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)


@app.get("/")
def root():
    return {
        "name": "Local RAG API",
        "status": "running",
        "docs": "/docs",
    }


_profile_logger = logging.getLogger("uvicorn.error")


@app.middleware("http")
async def profile_ask_request(request, call_next):
    if request.url.path != "/ask" or request.method.upper() != "POST":
        return await call_next(request)

    request_id = str(uuid4())
    token = begin_profile(request_id)
    started = perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    finally:
        total_ms = (perf_counter() - started) * 1000.0
        data = get_profile_data()
        record = {
            "event": "rag_ask_profile",
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": status_code,
            "request_total_ms": round(total_ms, 3),
            "stages_ms": {k: round(v, 3) for k, v in data["stages_ms"].items()},
            "metrics": data["metrics"],
        }
        _profile_logger.info("RAG_PROFILE %s", json.dumps(record, ensure_ascii=False, default=str))
        end_profile(token)
