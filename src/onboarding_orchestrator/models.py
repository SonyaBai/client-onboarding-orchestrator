"""Domain models for a client onboarding run."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _empty_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = str(value).strip()
    return stripped or None


def _require_email(value: str, field_name: str) -> str:
    if "@" not in value or value.startswith("@") or value.endswith("@"):
        raise ValueError(f"{field_name} must be an email address")
    return value


class TechStack(BaseModel):
    """Systems in the client's package."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    meta_ads: bool = True
    facebook_page: bool = True
    instagram: bool = True
    google_business_profile: bool = False
    scheduling_tool: str | None = None
    scheduling_tool_label: str | None = None

    @field_validator("scheduling_tool", "scheduling_tool_label", mode="before")
    @classmethod
    def _blank_optional(cls, value: str | None) -> str | None:
        return _empty_to_none(value)

    @field_validator("scheduling_tool")
    @classmethod
    def _normalize_tool(cls, value: str | None) -> str | None:
        return value.lower() if value else None

    @property
    def scheduling_label(self) -> str | None:
        if self.scheduling_tool_label:
            return self.scheduling_tool_label
        known = {"servicetitan": "ServiceTitan", "modmed": "ModMed"}
        if self.scheduling_tool is None:
            return None
        return known.get(self.scheduling_tool, self.scheduling_tool.replace("_", " ").replace("-", " ").title())

    @property
    def needs_meta_section(self) -> bool:
        return self.meta_ads or self.facebook_page or self.instagram


class PreviousAgency(BaseModel):
    """A prior marketing partner that may still hold access or files."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    has_previous_agency: bool = False
    agency_name: str | None = None
    contact_name: str | None = None
    contact_email: str | None = None

    @field_validator("agency_name", "contact_name", "contact_email", mode="before")
    @classmethod
    def _blank_optional(cls, value: str | None) -> str | None:
        return _empty_to_none(value)

    @field_validator("contact_email")
    @classmethod
    def _email(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _require_email(value, "previous_agency.contact_email")


class Client(BaseModel):
    """A signed client ready to be onboarded."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    business_name: str
    contact_name: str
    contact_email: str
    industry: str
    package_name: str
    tech_stack: TechStack
    contact_phone: str | None = None
    website: str | None = None
    previous_agency: PreviousAgency = Field(default_factory=PreviousAgency)
    notes: str | None = None
    client_id: str | None = None
    contract_signed_at: datetime | None = None

    @field_validator("business_name", "contact_name", "contact_email", "industry", "package_name")
    @classmethod
    def _required(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be empty")
        return value.strip()

    @field_validator("contact_email")
    @classmethod
    def _email(cls, value: str) -> str:
        return _require_email(value, "contact_email")

    @field_validator("contact_phone", "website", "notes", "client_id", mode="before")
    @classmethod
    def _blank_optional(cls, value: str | None) -> str | None:
        return _empty_to_none(value)


class ChecklistItem(BaseModel):
    """One tracked onboarding task."""

    id: str
    label: str
    category: Literal["access", "assets", "handoff"]
    completed: bool = False
    created_at: datetime
    completed_at: datetime | None = None
    required: bool = True


class AssetFolder(BaseModel):
    """One folder in the brand-asset manifest."""

    item_id: str
    name: str
    path: str
    description: str
    accepted_types: list[str]
    required: bool = True


class AssetManifest(BaseModel):
    """Folder plan and upload checklist for brand files."""

    client_id: str
    business_name: str
    root: str
    folders: list[AssetFolder]
    checklist: list[str]


class IntegrationResult(BaseModel):
    """A provider call, or the payload that demo mode would have sent."""

    provider: str
    action: str
    dry_run: bool
    summary: str
    request: dict[str, Any]
    response: dict[str, Any] | None = None


class OnboardingState(BaseModel):
    """Persisted checklist used by the follow-up tracker."""

    client_id: str
    business_name: str
    slug: str
    contact_name: str
    contact_email: str
    industry: str
    package_name: str
    contract_signed_at: datetime
    created_at: datetime
    updated_at: datetime
    mode: Literal["demo", "live"]
    generation_method: str
    slack_channel: str
    has_previous_agency: bool
    checklist: list[ChecklistItem]


class OnboardingResult(BaseModel):
    """Everything produced by one onboarding run."""

    client_id: str
    business_name: str
    slug: str
    mode: Literal["demo", "live"]
    generation_method: str
    slack_channel: str
    ghl_contact_id: str | None = None
    ghl_opportunity_id: str | None = None
    notion_page_id: str | None = None
    checklist: list[ChecklistItem]
    welcome_email: str
    access_guide: str
    release_email: str | None = None
    asset_manifest: AssetManifest
    integration_log: list[IntegrationResult]
    state_path: str
    output_dir: str


class FollowUpNudge(BaseModel):
    """A draft follow-up that names only the items still open."""

    client_id: str
    business_name: str
    contact_name: str
    contact_email: str
    missing_items: list[str]
    subject: str
    body: str


class FollowUpReport(BaseModel):
    """Result of scanning saved onboarding records."""

    threshold_hours: float
    checked_at: datetime
    clients_checked: int
    nudges: list[FollowUpNudge]
    skipped: list[str] = Field(default_factory=list)


class ChecklistUpdate(BaseModel):
    """Body for marking one checklist item."""

    completed: bool
