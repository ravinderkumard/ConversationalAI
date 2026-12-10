"""HTTP interface and end-to-end scenarios through FastAPI."""
from datetime import date

import pytest
from fastapi.testclient import TestClient

from wildlife.app.api import create_app
from wildlife.app.pipeline import build_app_context
from wildlife.nlu.parser import build_parser


@pytest.fixture
def client(tmp_path):
    # The API uses the real current date, so the data is seeded relative to it.
    context = build_app_context(db_path=str(tmp_path / "api.db"), parser=build_parser(use_encoder=False),
                                seed_data=True, read_only=False, today=date.today())
    with TestClient(create_app(context)) as test_client:
        yield test_client


def chat(client, message, role="caretaker"):
    response = client.post("/chat", json={"session_id": "t", "role": role, "message": message})
    assert response.status_code == 200
    return response.json()


def statuses(body):
    return [r["status"] for r in body["results"]]


def test_page_health_and_animals(client):
    assert "Release-Readiness" in client.get("/").text
    assert client.get("/health").json() == {
        "status": "ok", "service": "ok", "database": "ok", "encoder": "disabled"}
    assert len(client.get("/animals").json()) == 5
    animal = client.get("/animals/mam-0003").json()
    assert animal["latest_weight_g"] == 145 and len(animal["readiness"]["checks"]) == 5
    assert client.get("/animals/BRD-9999").status_code == 404


def test_release_flow_over_http(client):
    assert statuses(chat(client, "I clear MAM-0003", "veterinarian")) == ["succeeded"]
    assert statuses(chat(client, "Recommend it for release", "coordinator")) == ["pending_approval"]
    body = chat(client, "Approve it", "veterinarian")
    assert statuses(body) == ["succeeded", "simulated"]
    assert body["current_animal_id"] == "MAM-0003"


@pytest.mark.parametrize("payload", [
    {"session_id": "t", "role": "admin", "message": "hi"},
    {"session_id": "t", "role": "caretaker", "message": "   "},
    {"session_id": "", "role": "caretaker", "message": "hi"},
])
def test_bad_requests_are_rejected(client, payload):
    assert client.post("/chat", json=payload).status_code == 422


def test_long_message_gets_a_readable_reply(client):
    assert "too long" in chat(client, "a" * 600)["reply"]


def test_unexpected_error_never_claims_success(client, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(client.app.state.context.pipeline, "run_turn", boom)
    body = chat(client, "BRD-0006 weighs 190 g")
    assert statuses(body) == ["failed"] and "Succeeded" not in body["reply"]
