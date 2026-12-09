"""FastAPI application: the chat page and the HTTP interface (section 10.3).

Run from the repository root:
    uvicorn wildlife.app.api:app --app-dir src

The role is chosen in the page to simulate users. It is not authentication.
"""
from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from wildlife.app.pipeline import AppContext, build_app_context, failure_turn
from wildlife.contracts import ActionStatus, Role, StorageUnavailable, UnknownAnimal

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"
# Hard limit on the request body. The NLU rejects messages over 500 characters
# with a readable reply.
MAX_REQUEST_LENGTH = 2000


class ChatRequest(BaseModel):
    """Request body for POST /chat."""

    session_id: str = Field(..., min_length=1, max_length=128)
    role: Role
    message: str = Field(..., min_length=1, max_length=MAX_REQUEST_LENGTH)

    @field_validator("session_id", "message")
    @classmethod
    def _must_not_be_blank(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Value must not be blank.")
        return trimmed


class ActionResultPayload(BaseModel):
    status: ActionStatus
    code: str


class ChatResponse(BaseModel):
    """Response body for POST /chat."""

    reply: str
    results: list[ActionResultPayload] = Field(default_factory=list)
    current_animal_id: Optional[str] = None


class HealthResponse(BaseModel):
    status: str  # "ok" or "degraded"
    service: str
    database: str  # "ok", "read_only" or "unavailable"
    encoder: str  # "ok", "disabled" or "unavailable"


def _animal_payload(context: AppContext, animal_id: str) -> dict[str, Any]:
    domain = context.domain
    animal = domain.get_animal(animal_id)
    report = domain.evaluate_readiness(animal_id, date.today())
    return {
        **asdict(animal),
        "latest_weight_g": domain.latest_weight(animal_id),
        "recommendation_state": domain.recommendation_state(animal_id) or "none",
        "readiness": {"ready": report.ready, "checks": [asdict(c) for c in report.checks]},
    }


def create_app(context: Optional[AppContext] = None) -> FastAPI:
    """``context`` is injected by tests; otherwise it is built at start-up."""

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        if application.state.context is None:
            application.state.context = build_app_context()
            # Load the encoder now so the first message is not slow.
            application.state.context.parser.encoder_status()
        yield

    application = FastAPI(
        title="Wildlife Rehabilitation & Release-Readiness Coordinator",
        version="1.0.0",
        description="Group 61 Phase I web chat interface and HTTP API.",
        lifespan=lifespan,
    )
    application.state.context = context
    application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    def ctx(request: Request) -> AppContext:
        return request.app.state.context

    # Plain "def" endpoints run in a worker thread, so SQLite and the encoder
    # do not block the server.

    @application.get("/", include_in_schema=False)
    def serve_index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @application.get("/health", response_model=HealthResponse)
    def health(request: Request) -> HealthResponse:
        context = ctx(request)
        try:
            context.domain.find_animals()
            database = "read_only" if context.domain.repo.read_only else "ok"
        except StorageUnavailable:
            database = "unavailable"
        status = context.parser.encoder_status()
        encoder = "ok" if status["available"] else ("unavailable" if status["enabled"] else "disabled")
        healthy = database == "ok" and encoder != "unavailable"
        return HealthResponse(
            status="ok" if healthy else "degraded", service="ok", database=database, encoder=encoder
        )

    @application.post("/chat", response_model=ChatResponse)
    def chat(body: ChatRequest, request: Request) -> ChatResponse:
        try:
            turn = ctx(request).pipeline.run_turn(body.session_id, body.role, body.message)
        except Exception:
            logger.exception("Unexpected error handling /chat")
            turn = failure_turn()
        return ChatResponse(
            reply=turn.reply,
            results=[ActionResultPayload(status=r.status, code=r.code) for r in turn.results],
            current_animal_id=turn.current_animal_id,
        )

    @application.get("/animals")
    def list_animals(request: Request) -> list[dict[str, Any]]:
        try:
            return [asdict(a) for a in ctx(request).domain.find_animals()]
        except StorageUnavailable:
            raise HTTPException(status_code=503, detail="Database unavailable.")

    @application.get("/animals/{animal_id}")
    def get_animal(animal_id: str, request: Request) -> dict[str, Any]:
        normalized = animal_id.strip().upper()
        try:
            return _animal_payload(ctx(request), normalized)
        except UnknownAnimal:
            raise HTTPException(status_code=404, detail=f"Animal '{normalized}' not found.")
        except StorageUnavailable:
            raise HTTPException(status_code=503, detail="Database unavailable.")

    return application


logging.basicConfig(
    level=os.environ.get("WILDLIFE_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
app = create_app()
