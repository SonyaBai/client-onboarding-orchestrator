"""Webhook and follow-up HTTP endpoints."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from onboarding_orchestrator.api import create_app
from tests.helpers import ROOT, make_settings


def _payload(name: str) -> dict:
    return json.loads((ROOT / "examples" / name).read_text(encoding="utf-8"))


def test_health_webhook_and_followup(tmp_path) -> None:
    settings = make_settings(tmp_path)
    application = create_app(settings)
    with TestClient(application) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json() == {"status": "ok", "mode": "demo"}

        created = client.post("/webhooks/contract-signed", json=_payload("sample_servicetitan_client.json"))
        assert created.status_code == 200
        body = created.json()
        assert body["mode"] == "demo"
        assert body["slack_channel"].startswith("#client-summit-comfort-heating-air")
        assert "Northwind Digital Partners" in body["release_email"]
        client_id = body["client_id"]

        fetched = client.get(f"/onboarding/{client_id}")
        assert fetched.status_code == 200
        assert fetched.json()["business_name"] == "Summit Comfort Heating & Air"

        state = application.state.orchestrator.store.get(client_id)
        now = datetime.now(timezone.utc)
        revised = []
        for item in state.checklist:
            overdue = item.id == "meta_payment_method"
            revised.append(
                item.model_copy(
                    update={
                        "created_at": now - timedelta(hours=72 if overdue else 1),
                        "completed": False,
                        "completed_at": None,
                    }
                )
            )
        application.state.orchestrator.store.save(state.model_copy(update={"checklist": revised, "updated_at": now}))

        report = client.post("/followups/check", json={"threshold_hours": 48})
        assert report.status_code == 200
        nudges = report.json()["nudges"]
        assert len(nudges) == 1
        assert nudges[0]["missing_items"] == ["Add a payment method on the Meta ad account"]

        missing = client.get("/onboarding/does-not-exist")
        assert missing.status_code == 404


def test_webhook_secret_and_validation(tmp_path) -> None:
    settings = make_settings(tmp_path, webhook_secret="correct-secret")
    application = create_app(settings)
    payload = _payload("sample_modmed_client.json")
    with TestClient(application) as client:
        assert client.post("/webhooks/contract-signed", json=payload).status_code == 401
        rejected = client.post(
            "/webhooks/contract-signed",
            json=payload,
            headers={"X-Webhook-Secret": "wrong-secret"},
        )
        assert rejected.status_code == 401
        empty = client.post(
            "/webhooks/contract-signed",
            json={},
            headers={"X-Webhook-Secret": "correct-secret"},
        )
        assert empty.status_code == 422
        accepted = client.post(
            "/webhooks/contract-signed",
            json=payload,
            headers={"X-Webhook-Secret": "correct-secret"},
        )
        assert accepted.status_code == 200
        assert accepted.json()["release_email"] is None

        marked = client.post(
            f"/onboarding/{accepted.json()['client_id']}/checklist/photos",
            json={"completed": True},
            headers={"X-Webhook-Secret": "correct-secret"},
        )
        assert marked.status_code == 200
        assert marked.json()["completed"] is True


def test_live_mode_without_credentials_returns_400(tmp_path) -> None:
    application = create_app(make_settings(tmp_path, mode="live"))
    with TestClient(application) as client:
        response = client.post("/webhooks/contract-signed", json=_payload("sample_modmed_client.json"))
    assert response.status_code == 400
    detail = response.json()["detail"]
    for name in ("GHL_API_KEY", "GHL_LOCATION_ID", "GHL_PIPELINE_ID", "SLACK_BOT_TOKEN", "NOTION_API_KEY", "NOTION_PARENT_PAGE_ID"):
        assert name in detail


def test_followup_threshold_can_be_a_query_parameter(tmp_path) -> None:
    application = create_app(make_settings(tmp_path))
    with TestClient(application) as client:
        created = client.post("/webhooks/contract-signed", json=_payload("sample_modmed_client.json"))
        assert created.status_code == 200
        report = client.post("/followups/check?threshold_hours=0")
        assert report.status_code == 200
        assert report.json()["nudges"]
        assert report.json()["threshold_hours"] == 0
