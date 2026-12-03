"""HTTP API (FastAPI) - streams answers with Server-Sent Events and serves the web UI."""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.concurrency import iterate_in_threadpool

from . import __version__
from .config import Settings, get_settings
from .pipeline import ChatOptions, DataHubCopilot
from .prompting import ChatMessage

log = logging.getLogger(__name__)


class MessageIn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=20_000)


class OptionsIn(BaseModel):
    use_rag: bool = True
    use_adapter: bool = True  # adapter v2 + RAG scored best; ignored when no adapter is loaded
    temperature: float | None = Field(default=None, ge=0.0, le=1.5)
    max_new_tokens: int | None = Field(default=None, ge=16, le=4096)


class ChatRequest(BaseModel):
    messages: list[MessageIn] = Field(min_length=1, max_length=100)
    options: OptionsIn = OptionsIn()


class RetrieveRequest(BaseModel):
    query: str = Field(min_length=1, max_length=20_000)


def create_app(settings: Settings | None = None, engine: DataHubCopilot | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.engine = engine or DataHubCopilot.from_settings(settings)
        log.info(
            "DataHub Copilot ready (%s backend, %s data)", app.state.engine.llm.name, settings.data_source
        )
        yield

    app = FastAPI(title="DataHub Copilot API", version=__version__, lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def get_engine(request: Request) -> DataHubCopilot:
        return request.app.state.engine

    @app.get("/api/health")
    def health(request: Request) -> dict:
        eng = get_engine(request)
        return {
            "status": "ok",
            "version": __version__,
            "llm_backend": eng.llm.name,
            "model": settings.base_model if eng.llm.name == "hf" else None,
            "adapter": bool(getattr(eng.llm, "has_adapter", False)),
            "data_source": settings.data_source,
            "embedding_model": eng.index.embedder.name,
            "catalog": eng.catalog.stats(),
        }

    @app.post("/api/retrieve")
    def retrieve(body: RetrieveRequest, request: Request) -> dict:
        result = get_engine(request).retrieve(body.query)
        return {"entities": result.entities.summary(), "items": result.sources(), "context": result.context}

    @app.post("/api/chat")
    async def chat(body: ChatRequest, request: Request) -> StreamingResponse:
        if body.messages[-1].role != "user":
            raise HTTPException(422, "The last message must come from the user.")
        eng = get_engine(request)
        history = [ChatMessage(m.role, m.content) for m in body.messages]
        options = ChatOptions(**body.options.model_dump())
        stop = threading.Event()

        async def events() -> AsyncIterator[str]:
            try:
                async for event in iterate_in_threadpool(eng.chat(history, options, stop)):
                    if await request.is_disconnected():
                        stop.set()
                        break
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            except Exception as exc:  # report the failure to the client
                log.exception("chat failed")
                yield f"data: {json.dumps({'type': 'error', 'message': str(exc)})}\n\n"
            finally:
                stop.set()

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    # ---- web UI (built React app), served from the same origin when available
    dist = settings.frontend_dir
    if (dist / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str) -> FileResponse:
            candidate = (dist / path).resolve()
            if path and candidate.is_file() and dist.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(dist / "index.html")

    return app
