"""HTTP triggers for contract signing and the follow-up check."""

from __future__ import annotations

import hmac
import json
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from onboarding_orchestrator import __version__
from onboarding_orchestrator.config import Settings, load_settings
from onboarding_orchestrator.errors import ConfigurationError, IntegrationError
from onboarding_orchestrator.models import (
    ChecklistItem,
    ChecklistUpdate,
    Client,
    FollowUpReport,
    OnboardingResult,
    OnboardingState,
)
from onboarding_orchestrator.orchestrator import OnboardingOrchestrator


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the API. Tests pass an isolated Settings instance."""
    resolved = settings if settings is not None else load_settings()
    application = FastAPI(
        title="Client Onboarding Orchestrator",
        version=__version__,
        summary="Provision client onboarding across CRM, chat, docs, and a tailored access packet.",
    )
    application.state.orchestrator = OnboardingOrchestrator(resolved)

    @application.exception_handler(ConfigurationError)
    async def _configuration_error(_request: Request, exc: ConfigurationError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @application.exception_handler(IntegrationError)
    async def _integration_error(_request: Request, exc: IntegrationError) -> JSONResponse:
        return JSONResponse(status_code=502, content={"detail": str(exc), "provider": exc.provider})

    @application.get("/health")
    def health() -> dict[str, str]:
        orchestrator: OnboardingOrchestrator = application.state.orchestrator
        return {"status": "ok", "mode": orchestrator.mode}

    @application.post("/webhooks/contract-signed", response_model=OnboardingResult)
    def contract_signed(payload: Client, request: Request) -> OnboardingResult:
        orchestrator: OnboardingOrchestrator = application.state.orchestrator
        _check_secret(request, orchestrator.settings.webhook_secret)
        return orchestrator.run(payload)

    @application.post("/followups/check", response_model=FollowUpReport)
    async def followups(request: Request) -> FollowUpReport:
        orchestrator: OnboardingOrchestrator = application.state.orchestrator
        threshold = await _read_threshold(request)
        try:
            return orchestrator.check_followups(threshold)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.get("/onboarding/{client_id}", response_model=OnboardingState)
    def get_onboarding(client_id: str) -> OnboardingState:
        orchestrator: OnboardingOrchestrator = application.state.orchestrator
        try:
            state = orchestrator.store.get(client_id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if state is None:
            raise HTTPException(status_code=404, detail="Onboarding record not found.")
        return state

    @application.post("/onboarding/{client_id}/checklist/{item_id}", response_model=ChecklistItem)
    def update_checklist_item(client_id: str, item_id: str, body: ChecklistUpdate) -> ChecklistItem:
        orchestrator: OnboardingOrchestrator = application.state.orchestrator
        try:
            return orchestrator.set_item_completed(client_id, item_id, body.completed)
        except KeyError as exc:
            missing = str(exc.args[0]) if exc.args else ""
            if missing == item_id:
                raise HTTPException(status_code=404, detail="Checklist item not found.") from exc
            raise HTTPException(status_code=404, detail="Onboarding record not found.") from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return application


def _check_secret(request: Request, expected: str | None) -> None:
    if not expected:
        return
    provided = request.headers.get("X-Webhook-Secret", "")
    if not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Webhook secret does not match.")


async def _read_threshold(request: Request) -> float | None:
    """Accept threshold_hours from a JSON body or from the query string."""
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        raw = await request.body()
        if raw:
            try:
                data: dict[str, Any] = json.loads(raw)
            except json.JSONDecodeError as exc:
                raise HTTPException(status_code=400, detail="Request body must be JSON.") from exc
            if isinstance(data, dict) and data.get("threshold_hours") is not None:
                try:
                    return float(data["threshold_hours"])
                except (TypeError, ValueError) as exc:
                    raise HTTPException(status_code=400, detail="threshold_hours must be a number.") from exc
    query_value = request.query_params.get("threshold_hours")
    if query_value is not None and query_value != "":
        try:
            return float(query_value)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="threshold_hours must be a number.") from exc
    return None


app = create_app()
