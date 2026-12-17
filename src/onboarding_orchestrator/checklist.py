"""Conditional onboarding tasks shared by Slack, Notion, and follow-ups."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from onboarding_orchestrator.integrations.assets import ASSET_SPECS
from onboarding_orchestrator.models import ChecklistItem, Client

Category = Literal["access", "assets", "handoff"]


def stack_summary(client: Client) -> str:
    """Comma-separated systems that belong on this client's board."""
    stack = client.tech_stack
    parts: list[str] = []
    if stack.meta_ads:
        parts.append("Meta Ads")
    if stack.facebook_page:
        parts.append("Facebook Page")
    if stack.instagram:
        parts.append("Instagram")
    if stack.google_business_profile:
        parts.append("Google Business Profile")
    if stack.scheduling_label:
        parts.append(stack.scheduling_label)
    parts.append("brand asset collection")
    return ", ".join(parts)


def build_checklist(client: Client, created_at: datetime) -> list[ChecklistItem]:
    """Tasks for this package, including a prior-agency handoff when one is on file."""
    items: list[ChecklistItem] = []

    def add(item_id: str, label: str, category: Category) -> None:
        items.append(
            ChecklistItem(
                id=item_id,
                label=label,
                category=category,
                created_at=created_at,
            )
        )

    stack = client.tech_stack
    if stack.meta_ads:
        add("meta_ads_access", "Grant Meta Ads agency partner or admin access", "access")
        add("meta_payment_method", "Add a payment method on the Meta ad account", "access")
    if stack.facebook_page:
        add("facebook_page_access", "Grant Facebook Page admin access", "access")
    if stack.instagram:
        add("instagram_access", "Link Instagram and grant admin access", "access")
    if stack.google_business_profile:
        add(
            "gmb_manager_access",
            "Grant Google Business Profile (GMB) manager access",
            "access",
        )
    if stack.scheduling_tool and stack.scheduling_label:
        add(
            "scheduling_tool_access",
            f"Grant {stack.scheduling_label} access for scheduling integration",
            "access",
        )
    for spec in ASSET_SPECS:
        add(spec.item_id, f"Upload {spec.name}", "assets")
    if client.previous_agency.has_previous_agency:
        add("handoff_release_email", "Send the agency release and asset handoff email", "handoff")
        add("handoff_meta", "Track Meta Business Manager and Ad Account transfer", "handoff")
        add("handoff_social", "Track Facebook Page and Instagram transfer", "handoff")
        add("handoff_gmb", "Track Google Business Profile transfer", "handoff")
        add(
            "handoff_creatives",
            "Track creative asset transfer (logos, photos, videos, and other marketing materials)",
            "handoff",
        )
    return items


def merge_checklist(previous: list[ChecklistItem], current: list[ChecklistItem]) -> list[ChecklistItem]:
    """Keep completion and original age when a client is onboarded again."""
    prior = {item.id: item for item in previous}
    merged: list[ChecklistItem] = []
    for item in current:
        old = prior.get(item.id)
        if old is None:
            merged.append(item)
            continue
        merged.append(
            item.model_copy(
                update={
                    "completed": old.completed,
                    "completed_at": old.completed_at,
                    "created_at": old.created_at,
                }
            )
        )
    return merged
