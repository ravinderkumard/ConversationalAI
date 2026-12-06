"""FastAPI application hosting the static chat UI and Section 10.3 HTTP API.

Run locally from the repository root with:
    uvicorn wildlife.app.api:app --app-dir src --reload
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

from wildlife.contracts import ActionStatus, Role

logger = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent / "static"
MAX_MESSAGE_LENGTH = 1000
ANIMAL_ID_PATTERN = re.compile(r"\b(?:BRD|MAM|TRT)-\d{4}\b", re.IGNORECASE)

# Synthetic stub data used only while Member 1-3 backend modules are not yet wired.
_STUB_ANIMALS: dict[str, dict[str, Any]] = {
    "BRD-0007": {
        "animal_id": "BRD-0007",
        "species": "Barn Owl",
        "animal_group": "birds",
        "intake_date": "2026-11-28",
        "intake_weight_g": 310,
        "latest_weight_g": 365,
        "target_weight_g": 420,
        "rescue_reason": "Wing sprain near highway",
        "recommendation_state": "none",
        "readiness": {
            "ready": False,
            "checks": [
                {"id": "C1", "name": "Quarantine complete", "passed": True, "reason": "8+ days sample stub (preview)"},
                {"id": "C2", "name": "Target weight", "passed": False, "reason": "365 g of 420 g target"},
                {"id": "C3", "name": "Movement test", "passed": True, "reason": "Flight test: pass"},
                {"id": "C4", "name": "Independent feeding", "passed": False, "reason": "No assessment recorded"},
                {"id": "C5", "name": "Veterinary clearance", "passed": False, "reason": "Not yet granted"},
            ],
        },
    },
    "MAM-0003": {
        "animal_id": "MAM-0003",
        "species": "Indian Palm Squirrel",
        "animal_group": "small mammals",
        "intake_date": "2026-11-05",
        "intake_weight_g": 95,
        "latest_weight_g": 145,
        "target_weight_g": 140,
        "rescue_reason": "Orphaned juvenile, dehydration",
        "recommendation_state": "pending_approval",
        "readiness": {
            "ready": True,
            "checks": [
                {"id": "C1", "name": "Quarantine complete", "passed": True, "reason": "31 days since intake (>= 21 days)"},
                {"id": "C2", "name": "Target weight", "passed": True, "reason": "145 g >= 140 g target (within 7 days)"},
                {"id": "C3", "name": "Movement test", "passed": True, "reason": "Mobility test: pass"},
                {"id": "C4", "name": "Independent feeding", "passed": True, "reason": "Independent feeding recorded"},
                {"id": "C5", "name": "Veterinary clearance", "passed": True, "reason": "Granted by veterinarian"},
            ],
        },
    },
    "TRT-0001": {
        "animal_id": "TRT-0001",
        "species": "Indian Star Tortoise",
        "animal_group": "turtles",
        "intake_date": "2026-11-20",
        "intake_weight_g": 520,
        "latest_weight_g": 530,
        "target_weight_g": 550,
        "rescue_reason": "Minor shell abrasion",
        "recommendation_state": "none",
        "readiness": {
            "ready": False,
            "checks": [
                {"id": "C1", "name": "Quarantine complete", "passed": False, "reason": "16 of 30 days elapsed"},
                {"id": "C2", "name": "Target weight", "passed": False, "reason": "530 g of 550 g target"},
                {"id": "C3", "name": "Movement test", "passed": False, "reason": "Swim and mobility test pending"},
                {"id": "C4", "name": "Independent feeding", "passed": True, "reason": "Independent feeding recorded"},
                {"id": "C5", "name": "Veterinary clearance", "passed": False, "reason": "Not yet granted"},
            ],
        },
    },
}

_STUB_SESSIONS: dict[str, str | None] = {}


class ChatRequest(BaseModel):
    """Request body for POST /chat."""

    session_id: str = Field(..., min_length=1, max_length=128)
    role: Role
    message: str = Field(..., min_length=1, max_length=MAX_MESSAGE_LENGTH)

    @field_validator("session_id", "message")
    @classmethod
    def _must_not_be_blank(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Value must not be blank.")
        return trimmed


class ActionResultPayload(BaseModel):
    """Action status item returned inside POST /chat responses."""

    status: ActionStatus
    code: str


class ChatResponse(BaseModel):
    """Response body for POST /chat."""

    reply: str
    results: list[ActionResultPayload] = Field(default_factory=list)
    current_animal_id: str | None = None


class HealthResponse(BaseModel):
    """Response body for GET /health."""

    status: str
    service: str
    database: str
    encoder: str
    mode: str


def _try_run_pipeline(request: ChatRequest) -> ChatResponse | None:
    """Delegate to wildlife.app.pipeline if implemented; otherwise return None."""
    try:
        from wildlife.app import pipeline  # type: ignore[import-not-found]
    except ImportError:
        return None

    run_turn = getattr(pipeline, "run_turn", None)
    if run_turn is None:
        return None

    result = run_turn(
        session_id=request.session_id,
        role=request.role,
        message=request.message,
    )
    return ChatResponse(**result)


def _handle_stub_chat(request: ChatRequest) -> ChatResponse:
    """Provide deterministic preview responses while backend modules are unbuilt.

    Follows Design Principle 2 ('No unearned success'): write-like requests report
    `simulated` (never `succeeded`) and clearly state that the SQLite backend is not
    connected yet.
    """
    text_lower = request.message.lower()
    match = ANIMAL_ID_PATTERN.search(request.message)
    if match:
        _STUB_SESSIONS[request.session_id] = match.group(0).upper()
    elif "owl" in text_lower:
        _STUB_SESSIONS[request.session_id] = "BRD-0007"
    elif "squirrel" in text_lower:
        _STUB_SESSIONS[request.session_id] = "MAM-0003"
    elif "turtle" in text_lower or "tortoise" in text_lower:
        _STUB_SESSIONS[request.session_id] = "TRT-0001"

    current_id = _STUB_SESSIONS.get(request.session_id)

    if any(word in text_lower for word in ("antibiotic", "dose", "dosage", "diagnos", "prescribe", "medication")):
        return ChatResponse(
            reply=(
                "Declined: I cannot provide medical diagnoses, treatment, or medication advice. "
                "Please consult a veterinarian directly. I can help record observations, check release readiness, "
                "or manage clearances and release recommendations."
            ),
            results=[],
            current_animal_id=current_id,
        )

    if "list" in text_lower and "animal" in text_lower:
        listing = ", ".join(
            f"{aid} ({info['species']})" for aid, info in _STUB_ANIMALS.items()
        )
        return ChatResponse(
            reply=f"Preview animals available in the stub host: {listing}.",
            results=[],
            current_animal_id=current_id,
        )

    if any(word in text_lower for word in ("ready", "readiness", "status", "check")):
        if not current_id:
            return ChatResponse(
                reply="Which animal would you like to check? Try BRD-0007, MAM-0003, or TRT-0001.",
                results=[],
                current_animal_id=None,
            )
        animal = _STUB_ANIMALS.get(current_id)
        if not animal:
            return ChatResponse(
                reply=f"Unknown animal '{current_id}'. Available preview IDs: BRD-0007, MAM-0003, TRT-0001.",
                results=[],
                current_animal_id=None,
            )
        checks = animal["readiness"]["checks"]
        passed = [f"{c['id']} ({c['name']})" for c in checks if c["passed"]]
        failed = [f"{c['id']} ({c['name']}: {c['reason']})" for c in checks if not c["passed"]]
        state_label = "ready for release recommendation" if animal["readiness"]["ready"] else "not ready for release"
        return ChatResponse(
            reply=(
                f"[Stub preview] {current_id} ({animal['species']}) is {state_label}.\n"
                f"Passed: {', '.join(passed) if passed else 'none'}.\n"
                f"Open: {', '.join(failed) if failed else 'none'}."
            ),
            results=[],
            current_animal_id=current_id,
        )

    if "clear" in text_lower and request.role != Role.VETERINARIAN:
        return ChatResponse(
            reply=(
                f"Failed: only the veterinarian role can grant or refuse medical clearance "
                f"(current role: {request.role.value})."
            ),
            results=[ActionResultPayload(status=ActionStatus.FAILED, code="role_not_permitted")],
            current_animal_id=current_id,
        )

    if "approve" in text_lower:
        if request.role != Role.VETERINARIAN:
            return ChatResponse(
                reply=(
                    f"Failed: only the veterinarian role can approve a release recommendation "
                    f"(current role: {request.role.value})."
                ),
                results=[ActionResultPayload(status=ActionStatus.FAILED, code="role_not_permitted")],
                current_animal_id=current_id,
            )
        return ChatResponse(
            reply=(
                f"[Stub preview] Approval previewed for {current_id or 'selected animal'}. "
                "No database record was changed because SQLite domain services are not wired yet."
            ),
            results=[ActionResultPayload(status=ActionStatus.SIMULATED, code="stub_approval_preview")],
            current_animal_id=current_id,
        )

    if any(word in text_lower for word in ("recommend", "release")):
        if request.role == Role.CARETAKER:
            return ChatResponse(
                reply="Failed: only a coordinator or veterinarian can request a release recommendation.",
                results=[ActionResultPayload(status=ActionStatus.FAILED, code="role_not_permitted")],
                current_animal_id=current_id,
            )
        animal = _STUB_ANIMALS.get(current_id or "")
        if animal and not animal["readiness"]["ready"]:
            open_checks = [c["name"] for c in animal["readiness"]["checks"] if not c["passed"]]
            return ChatResponse(
                reply=(
                    f"Failed: release recommendation blocked for {current_id}. "
                    f"Incomplete checks: {', '.join(open_checks)}."
                ),
                results=[ActionResultPayload(status=ActionStatus.FAILED, code="release_blocked")],
                current_animal_id=current_id,
            )
        return ChatResponse(
            reply=(
                f"[Stub preview] Release recommendation for {current_id or 'animal'} would enter "
                "pending approval once Member 3 domain persistence is connected."
            ),
            results=[ActionResultPayload(status=ActionStatus.PENDING_APPROVAL, code="stub_pending_preview")],
            current_animal_id=current_id,
        )

    if any(word in text_lower for word in ("register", "intake", "weight", "weighs", "flight", "mobility", "feeding", "note", "clear")):
        return ChatResponse(
            reply=(
                f"[Stub preview] Received '{request.message}' as {request.role.value}. "
                "No record was saved because NLU, dialogue, and SQLite domain modules are not wired yet."
            ),
            results=[ActionResultPayload(status=ActionStatus.SIMULATED, code="stub_host_preview")],
            current_animal_id=current_id,
        )

    return ChatResponse(
        reply=(
            "Welcome to the Wildlife Release-Readiness Coordinator (stub host). "
            "Try asking about BRD-0007, MAM-0003, or TRT-0001 (e.g., 'List animals', "
            "'Is BRD-0007 ready?', or 'Recommend MAM-0003 for release')."
        ),
        results=[],
        current_animal_id=current_id,
    )


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    application = FastAPI(
        title="Wildlife Rehabilitation & Release-Readiness Coordinator",
        version="0.1.0",
        description="Group 61 Phase I web chat interface and HTTP API.",
    )

    if STATIC_DIR.is_dir():
        application.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @application.get("/", include_in_schema=False)
    async def serve_index() -> FileResponse:
        index_path = STATIC_DIR / "index.html"
        if not index_path.is_file():
            raise HTTPException(status_code=404, detail="Frontend index.html not found.")
        return FileResponse(index_path)

    @application.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        return HealthResponse(
            status="ok",
            service="ok",
            database="unavailable",
            encoder="unavailable",
            mode="stub",
        )

    @application.post("/chat", response_model=ChatResponse)
    async def chat(request: ChatRequest) -> ChatResponse:
        try:
            pipeline_response = _try_run_pipeline(request)
            if pipeline_response is not None:
                return pipeline_response
            return _handle_stub_chat(request)
        except HTTPException:
            raise
        except Exception:
            logger.exception("Unexpected error handling /chat request")
            return ChatResponse(
                reply="Failed: an unexpected server error occurred. No records were changed.",
                results=[ActionResultPayload(status=ActionStatus.FAILED, code="internal_error")],
                current_animal_id=None,
            )

    @application.get("/animals/{animal_id}")
    async def get_animal(animal_id: str) -> dict[str, Any]:
        normalized_id = animal_id.strip().upper()
        animal = _STUB_ANIMALS.get(normalized_id)
        if animal is None:
            raise HTTPException(status_code=404, detail=f"Animal '{normalized_id}' not found.")
        return animal

    return application


app = create_app()
