"""Runtime configuration loaded from the environment and an optional .env file."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from onboarding_orchestrator.errors import ConfigurationError
from onboarding_orchestrator.textutil import csv_values

LIVE_CREDENTIALS: tuple[tuple[str, str], ...] = (
    ("ghl_api_key", "GHL_API_KEY"),
    ("ghl_location_id", "GHL_LOCATION_ID"),
    ("ghl_pipeline_id", "GHL_PIPELINE_ID"),
    ("slack_bot_token", "SLACK_BOT_TOKEN"),
    ("notion_api_key", "NOTION_API_KEY"),
    ("notion_parent_page_id", "NOTION_PARENT_PAGE_ID"),
)


class Settings(BaseSettings):
    """Credentials and paths for demo or live onboarding."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
        str_strip_whitespace=True,
    )

    mode: Literal["demo", "live"] | None = None
    onboarding_contact_email: str | None = None
    onboarding_team_name: str = "Client Onboarding"

    ghl_api_key: str | None = None
    ghl_location_id: str | None = None
    ghl_pipeline_id: str | None = None
    ghl_pipeline_stage_id: str | None = None
    ghl_base_url: str = "https://services.leadconnectorhq.com"

    slack_bot_token: str | None = None
    slack_team_member_ids: str | None = None
    slack_guest_emails: str | None = None
    slack_channel_private: bool = True

    notion_api_key: str | None = None
    notion_parent_page_id: str | None = None
    notion_version: str = "2022-06-28"

    ai_provider: Literal["auto", "anthropic", "xai", "template"] = "auto"
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-sonnet-4-5"
    xai_api_key: str | None = None
    xai_model: str = "grok-3"
    xai_base_url: str = "https://api.x.ai/v1"

    followup_threshold_hours: float = 48
    state_dir: Path = Path("data/state")
    output_dir: Path = Path("output")
    webhook_secret: str | None = None

    @field_validator("onboarding_team_name", mode="before")
    @classmethod
    def _team_name(cls, value: object) -> object:
        if value is None or (isinstance(value, str) and value.strip() == ""):
            return "Client Onboarding"
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator(
        "onboarding_contact_email",
        "ghl_api_key",
        "ghl_location_id",
        "ghl_pipeline_id",
        "ghl_pipeline_stage_id",
        "slack_bot_token",
        "slack_team_member_ids",
        "slack_guest_emails",
        "notion_api_key",
        "notion_parent_page_id",
        "anthropic_api_key",
        "xai_api_key",
        "webhook_secret",
        mode="before",
    )
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        if isinstance(value, str) and value.strip() == "":
            return None
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("mode", mode="before")
    @classmethod
    def _normalize_mode(cls, value: object) -> object:
        if value is None:
            return None
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered == "":
                return None
            if lowered not in {"demo", "live"}:
                raise ValueError("mode must be demo or live")
            return lowered
        return value

    @field_validator("ai_provider", mode="before")
    @classmethod
    def _normalize_provider(cls, value: object) -> object:
        if isinstance(value, str):
            lowered = value.strip().lower()
            if lowered == "":
                return "auto"
            return lowered
        return value

    @field_validator("followup_threshold_hours")
    @classmethod
    def _threshold(cls, value: float) -> float:
        if value < 0:
            raise ValueError("followup_threshold_hours must be zero or greater")
        return float(value)

    @field_validator("ghl_base_url", "xai_base_url")
    @classmethod
    def _strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    def team_member_ids(self) -> list[str]:
        return csv_values(self.slack_team_member_ids)

    def guest_emails(self) -> list[str]:
        return csv_values(self.slack_guest_emails)

    def missing_live_credentials(self) -> list[str]:
        missing: list[str] = []
        for attr, env_name in LIVE_CREDENTIALS:
            if not getattr(self, attr):
                missing.append(env_name)
        return missing

    def live_credentials_present(self) -> bool:
        return not self.missing_live_credentials()

    def resolved_mode(self) -> Literal["demo", "live"]:
        """Explicit mode wins. Otherwise live is used only when every integration key is set."""
        if self.mode in {"demo", "live"}:
            return self.mode
        if self.live_credentials_present():
            return "live"
        return "demo"

    def resolved_ai_provider(self) -> Literal["anthropic", "xai", "template"]:
        """Pick an LLM, or the template fallback when no key is configured."""
        choice = self.ai_provider
        if choice == "template":
            return "template"
        if choice == "anthropic":
            if not self.anthropic_api_key:
                raise ConfigurationError("AI_PROVIDER is anthropic and ANTHROPIC_API_KEY is empty.")
            return "anthropic"
        if choice == "xai":
            if not self.xai_api_key:
                raise ConfigurationError("AI_PROVIDER is xai and XAI_API_KEY is empty.")
            return "xai"
        if self.anthropic_api_key:
            return "anthropic"
        if self.xai_api_key:
            return "xai"
        return "template"


def load_settings(
    *,
    mode: str | None = None,
    output_dir: Path | None = None,
    state_dir: Path | None = None,
) -> Settings:
    """Load settings, then apply explicit CLI overrides."""
    settings = Settings()
    updates: dict[str, object] = {}
    if mode is not None:
        normalized = mode.strip().lower()
        if normalized not in {"demo", "live"}:
            raise ConfigurationError("mode must be demo or live.")
        updates["mode"] = normalized
    if output_dir is not None:
        updates["output_dir"] = output_dir
    if state_dir is not None:
        updates["state_dir"] = state_dir
    if updates:
        settings = settings.model_copy(update=updates)
    return settings
