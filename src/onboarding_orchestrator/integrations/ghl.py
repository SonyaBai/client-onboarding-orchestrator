"""GoHighLevel contact and onboarding pipeline provisioning."""

from __future__ import annotations

from typing import Any

from onboarding_orchestrator.config import Settings
from onboarding_orchestrator.errors import IntegrationError
from onboarding_orchestrator.integrations import http as http_client
from onboarding_orchestrator.models import Client, IntegrationResult
from onboarding_orchestrator.textutil import split_name

GHL_VERSION = "2021-07-28"


class GoHighLevelIntegration:
    """Create or update the contact, then open an onboarding pipeline record."""

    def __init__(self, settings: Settings, dry_run: bool) -> None:
        self.settings = settings
        self.dry_run = dry_run

    def provision(self, client: Client, client_id: str) -> list[IntegrationResult]:
        contact_body = self._contact_body(client)
        contact_url = f"{self.settings.ghl_base_url}/contacts/upsert"
        contact_headers = self._headers()
        if self.dry_run:
            contact_id = f"dryrun-contact-{client_id}"
            contact_response: dict[str, Any] = {"contact": {"id": contact_id}, "dry_run": True}
        else:
            contact_response = http_client.send_json(
                method="POST",
                url=contact_url,
                headers=contact_headers,
                json_body=contact_body,
                provider="gohighlevel",
            )
            contact_id = _contact_id(contact_response)
            if not contact_id:
                raise IntegrationError("gohighlevel", "Contact upsert did not return a contact id.")

        contact_result = IntegrationResult(
            provider="gohighlevel",
            action="upsert_contact",
            dry_run=self.dry_run,
            summary=f"Upsert the contact for {client.business_name}.",
            request=http_client.request_record(
                method="POST",
                url=contact_url,
                headers=contact_headers,
                json_body=contact_body,
            ),
            response=contact_response,
        )

        stage_id = self._stage_id()
        opportunity_body = self._opportunity_body(client, contact_id, stage_id)
        opportunity_url = f"{self.settings.ghl_base_url}/opportunities/"
        if self.dry_run:
            opportunity_id = f"dryrun-opportunity-{client_id}"
            opportunity_response: dict[str, Any] = {
                "opportunity": {"id": opportunity_id},
                "dry_run": True,
            }
        else:
            opportunity_response = http_client.send_json(
                method="POST",
                url=opportunity_url,
                headers=contact_headers,
                json_body=opportunity_body,
                provider="gohighlevel",
            )
            if not _opportunity_id(opportunity_response):
                raise IntegrationError("gohighlevel", "Pipeline record did not return an opportunity id.")

        stage_note = (
            "Using GHL_PIPELINE_STAGE_ID."
            if self.settings.ghl_pipeline_stage_id
            else "pipelineStageId is resolved from the first stage on the pipeline when it is not set."
        )
        opportunity_result = IntegrationResult(
            provider="gohighlevel",
            action="create_pipeline_record",
            dry_run=self.dry_run,
            summary=f"Create the onboarding pipeline record for {client.business_name}. {stage_note}",
            request=http_client.request_record(
                method="POST",
                url=opportunity_url,
                headers=contact_headers,
                json_body=opportunity_body,
            ),
            response=opportunity_response,
        )
        return [contact_result, opportunity_result]

    def _headers(self) -> dict[str, str]:
        token = self.settings.ghl_api_key or "dry-run"
        return {
            "Authorization": f"Bearer {token}",
            "Version": GHL_VERSION,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _contact_body(self, client: Client) -> dict[str, Any]:
        first, last = split_name(client.contact_name)
        body: dict[str, Any] = {
            "locationId": self.settings.ghl_location_id or "GHL_LOCATION_ID",
            "firstName": first,
            "lastName": last,
            "name": client.contact_name,
            "email": client.contact_email,
            "companyName": client.business_name,
            "source": "client-onboarding-orchestrator",
            "tags": ["client-onboarding"],
        }
        if client.contact_phone:
            body["phone"] = client.contact_phone
        if client.website:
            body["website"] = client.website
        return body

    def _opportunity_body(self, client: Client, contact_id: str, stage_id: str | None) -> dict[str, Any]:
        body: dict[str, Any] = {
            "locationId": self.settings.ghl_location_id or "GHL_LOCATION_ID",
            "pipelineId": self.settings.ghl_pipeline_id or "GHL_PIPELINE_ID",
            "contactId": contact_id,
            "name": f"{client.business_name} - Onboarding",
            "status": "open",
            "source": "client-onboarding-orchestrator",
        }
        if stage_id:
            body["pipelineStageId"] = stage_id
        return body

    def _stage_id(self) -> str | None:
        if self.settings.ghl_pipeline_stage_id:
            return self.settings.ghl_pipeline_stage_id
        if self.dry_run:
            return None
        url = f"{self.settings.ghl_base_url}/opportunities/pipelines"
        payload = http_client.send_json(
            method="GET",
            url=url,
            headers=self._headers(),
            params={"locationId": self.settings.ghl_location_id or ""},
            provider="gohighlevel",
        )
        pipeline_id = self.settings.ghl_pipeline_id
        for pipeline in payload.get("pipelines", []):
            if pipeline.get("id") != pipeline_id:
                continue
            stages = pipeline.get("stages") or []
            if stages and stages[0].get("id"):
                return str(stages[0]["id"])
        raise IntegrationError(
            "gohighlevel",
            "Set GHL_PIPELINE_STAGE_ID. The pipeline did not include a stage id to use.",
        )


def _contact_id(payload: dict[str, Any]) -> str | None:
    contact = payload.get("contact")
    if isinstance(contact, dict) and contact.get("id"):
        return str(contact["id"])
    if payload.get("id"):
        return str(payload["id"])
    return None


def _opportunity_id(payload: dict[str, Any]) -> str | None:
    opportunity = payload.get("opportunity")
    if isinstance(opportunity, dict) and opportunity.get("id"):
        return str(opportunity["id"])
    if payload.get("id"):
        return str(payload["id"])
    return None
