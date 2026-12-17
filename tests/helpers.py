"""Shared fixtures data for the onboarding test suite."""

from __future__ import annotations

from pathlib import Path

from onboarding_orchestrator.config import Settings
from onboarding_orchestrator.models import Client

ROOT = Path(__file__).resolve().parents[1]

FOLDER_NAMES = [
    "Logo files",
    "Brand Guidelines",
    "Photos",
    "Videos",
    "Other Marketing Materials",
]

SECRET_ENV_VARS = (
    "MODE",
    "AI_PROVIDER",
    "GHL_API_KEY",
    "GHL_LOCATION_ID",
    "GHL_PIPELINE_ID",
    "GHL_PIPELINE_STAGE_ID",
    "SLACK_BOT_TOKEN",
    "SLACK_TEAM_MEMBER_IDS",
    "SLACK_GUEST_EMAILS",
    "NOTION_API_KEY",
    "NOTION_PARENT_PAGE_ID",
    "ANTHROPIC_API_KEY",
    "XAI_API_KEY",
    "WEBHOOK_SECRET",
    "ONBOARDING_CONTACT_EMAIL",
    "ONBOARDING_TEAM_NAME",
)


def make_settings(tmp_path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "mode": "demo",
        "state_dir": tmp_path / "state",
        "output_dir": tmp_path / "output",
        "ghl_api_key": None,
        "ghl_location_id": None,
        "ghl_pipeline_id": None,
        "ghl_pipeline_stage_id": None,
        "slack_bot_token": None,
        "slack_team_member_ids": None,
        "slack_guest_emails": None,
        "notion_api_key": None,
        "notion_parent_page_id": None,
        "anthropic_api_key": None,
        "xai_api_key": None,
        "webhook_secret": None,
        "onboarding_contact_email": None,
        "ai_provider": "template",
        "onboarding_team_name": "Client Onboarding",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[arg-type]


def load_example(name: str) -> Client:
    return Client.model_validate_json((ROOT / "examples" / name).read_text(encoding="utf-8"))
