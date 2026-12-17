"""Run provisioning, packet generation, and the follow-up scan."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from onboarding_orchestrator.ai_generator import AIGenerator, render_followup_nudge
from onboarding_orchestrator.checklist import build_checklist, merge_checklist
from onboarding_orchestrator.config import Settings
from onboarding_orchestrator.errors import ConfigurationError
from onboarding_orchestrator.integrations.assets import AssetCollection
from onboarding_orchestrator.integrations.ghl import GoHighLevelIntegration
from onboarding_orchestrator.integrations.notion import NotionIntegration
from onboarding_orchestrator.integrations.slack import SlackIntegration
from onboarding_orchestrator.models import (
    ChecklistItem,
    Client,
    FollowUpNudge,
    FollowUpReport,
    OnboardingResult,
    OnboardingState,
)
from onboarding_orchestrator.state import StateStore
from onboarding_orchestrator.textutil import default_client_id, safe_token, slugify

logger = logging.getLogger("onboarding_orchestrator")


class OnboardingOrchestrator:
    """Coordinate one client from a signed contract through tracked follow-up."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.mode = settings.resolved_mode()
        self.dry_run = self.mode != "live"
        self.store = StateStore(settings.state_dir)
        self.ghl = GoHighLevelIntegration(settings, self.dry_run)
        self.slack = SlackIntegration(settings, self.dry_run)
        self.notion = NotionIntegration(settings, self.dry_run)
        self.assets = AssetCollection(settings, self.dry_run)
        self.ai = AIGenerator(settings, self.dry_run)

    def run(self, client: Client) -> OnboardingResult:
        if not self.dry_run:
            missing = self.settings.missing_live_credentials()
            if missing:
                raise ConfigurationError(
                    "Live mode needs API credentials in .env. Missing: " + ", ".join(missing) + "."
                )

        now = _utcnow()
        prepared = _prepare_client(client, now)
        client_id = prepared.client_id or ""
        slug = slugify(prepared.business_name)
        previous = self.store.get(client_id)
        checklist = build_checklist(prepared, now)
        if previous is not None:
            checklist = merge_checklist(previous.checklist, checklist)

        logger.info("Onboarding %s in %s mode", prepared.business_name, self.mode)
        integration_log = []
        integration_log.extend(self.ghl.provision(prepared, client_id))
        manifest = self.assets.build(prepared, client_id)
        integration_log.append(self.assets.as_result(manifest))
        packet = self.ai.generate(prepared)
        notion_result, notion_page_id = self.notion.create_board(prepared, client_id, checklist)
        integration_log.append(notion_result)
        slack_results, channel = self.slack.provision(prepared, client_id, checklist)
        integration_log.extend(slack_results)

        created_at = previous.created_at if previous is not None else now
        state = OnboardingState(
            client_id=client_id,
            business_name=prepared.business_name,
            slug=slug,
            contact_name=prepared.contact_name,
            contact_email=prepared.contact_email,
            industry=prepared.industry,
            package_name=prepared.package_name,
            contract_signed_at=prepared.contract_signed_at or now,
            created_at=created_at,
            updated_at=now,
            mode=self.mode,
            generation_method=packet.method,
            slack_channel=channel,
            has_previous_agency=prepared.previous_agency.has_previous_agency,
            checklist=checklist,
        )
        state_path = self.store.save(state)
        output_dir = self._write_outputs(state, packet.welcome_email, packet.access_guide, packet.release_email, manifest, integration_log)

        return OnboardingResult(
            client_id=client_id,
            business_name=prepared.business_name,
            slug=slug,
            mode=self.mode,
            generation_method=packet.method,
            slack_channel=channel,
            ghl_contact_id=_nested_id(integration_log, "upsert_contact", "contact"),
            ghl_opportunity_id=_nested_id(integration_log, "create_pipeline_record", "opportunity"),
            notion_page_id=notion_page_id,
            checklist=checklist,
            welcome_email=packet.welcome_email,
            access_guide=packet.access_guide,
            release_email=packet.release_email,
            asset_manifest=manifest,
            integration_log=integration_log,
            state_path=str(state_path),
            output_dir=str(output_dir),
        )

    def check_followups(self, threshold_hours: float | None = None) -> FollowUpReport:
        threshold = self.settings.followup_threshold_hours if threshold_hours is None else float(threshold_hours)
        if threshold < 0:
            raise ValueError("threshold_hours must be zero or greater")
        now = _utcnow()
        states, skipped = self.store.load_all()
        nudges: list[FollowUpNudge] = []
        window = timedelta(hours=threshold)
        for state in states:
            missing: list[str] = []
            for item in state.checklist:
                if item.completed:
                    continue
                created = item.created_at
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                if now - created >= window:
                    missing.append(item.label)
            if not missing:
                continue
            subject, body = render_followup_nudge(state, missing, self.settings.onboarding_team_name)
            nudges.append(
                FollowUpNudge(
                    client_id=state.client_id,
                    business_name=state.business_name,
                    contact_name=state.contact_name,
                    contact_email=state.contact_email,
                    missing_items=missing,
                    subject=subject,
                    body=body,
                )
            )
        return FollowUpReport(
            threshold_hours=threshold,
            checked_at=now,
            clients_checked=len(states),
            nudges=nudges,
            skipped=skipped,
        )

    def set_item_completed(self, client_id: str, item_id: str, completed: bool) -> ChecklistItem:
        state = self.store.get(safe_token(client_id))
        if state is None:
            raise KeyError(client_id)
        now = _utcnow()
        updated: ChecklistItem | None = None
        items: list[ChecklistItem] = []
        for item in state.checklist:
            if item.id != item_id:
                items.append(item)
                continue
            updated = item.model_copy(
                update={"completed": completed, "completed_at": now if completed else None}
            )
            items.append(updated)
        if updated is None:
            raise KeyError(item_id)
        self.store.save(state.model_copy(update={"checklist": items, "updated_at": now}))
        return updated

    def _write_outputs(self, state: OnboardingState, welcome: str, guide: str, release: str | None, manifest, log) -> Path:
        directory = self.settings.output_dir / state.client_id
        directory.mkdir(parents=True, exist_ok=True)
        _write_text(directory / "welcome_email.md", welcome)
        _write_text(directory / "access_guide.md", guide)
        release_name = None
        if release is not None:
            release_name = "agency_release_email.md"
            _write_text(directory / release_name, release)
        _write_json(directory / "asset_manifest.json", manifest.model_dump(mode="json"))
        log_name = "dry_run_log.json" if self.dry_run else "integration_log.json"
        _write_json(directory / log_name, [entry.model_dump(mode="json") for entry in log])
        record = {
            "client_id": state.client_id,
            "business_name": state.business_name,
            "mode": state.mode,
            "generation_method": state.generation_method,
            "slack_channel": state.slack_channel,
            "checklist": [item.model_dump(mode="json") for item in state.checklist],
            "files": {
                "welcome_email": "welcome_email.md",
                "access_guide": "access_guide.md",
                "agency_release_email": release_name,
                "asset_manifest": "asset_manifest.json",
                "integration_log": log_name,
            },
        }
        _write_json(directory / "onboarding_record.json", record)
        return directory


def _prepare_client(client: Client, now: datetime) -> Client:
    client_id = safe_token(client.client_id) if client.client_id else default_client_id(client.business_name, client.contact_email)
    signed = client.contract_signed_at or now
    if signed.tzinfo is None:
        signed = signed.replace(tzinfo=timezone.utc)
    return client.model_copy(update={"client_id": client_id, "contract_signed_at": signed})


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _write_text(path: Path, content: str) -> None:
    path.write_text(content if content.endswith("\n") else content + "\n", encoding="utf-8")


def _write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _nested_id(log, action: str, key: str) -> str | None:
    for entry in log:
        if entry.action != action or not entry.response:
            continue
        nested = entry.response.get(key)
        if isinstance(nested, dict) and nested.get("id"):
            return str(nested["id"])
    return None
