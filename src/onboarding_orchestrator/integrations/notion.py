"""Notion onboarding page populated with stack-specific tasks."""

from __future__ import annotations

from typing import Any

from onboarding_orchestrator.checklist import stack_summary
from onboarding_orchestrator.config import Settings
from onboarding_orchestrator.integrations import http as http_client
from onboarding_orchestrator.models import ChecklistItem, Client, IntegrationResult

NOTION_PAGES = "https://api.notion.com/v1/pages"


class NotionIntegration:
    """Create a client onboarding page under the configured parent page."""

    def __init__(self, settings: Settings, dry_run: bool) -> None:
        self.settings = settings
        self.dry_run = dry_run

    def create_board(
        self,
        client: Client,
        client_id: str,
        checklist: list[ChecklistItem],
    ) -> tuple[IntegrationResult, str]:
        body = self._page_body(client, checklist)
        headers = self._headers()
        if self.dry_run:
            page_id = f"dryrun-page-{client_id}"
            response: dict[str, Any] = {"id": page_id, "url": None, "dry_run": True}
        else:
            response = http_client.send_json(
                method="POST",
                url=NOTION_PAGES,
                headers=headers,
                json_body=body,
                provider="notion",
            )
            page_id = str(response.get("id") or "")
        result = IntegrationResult(
            provider="notion",
            action="create_onboarding_page",
            dry_run=self.dry_run,
            summary=f"Create the Notion onboarding page for {client.business_name}.",
            request=http_client.request_record(method="POST", url=NOTION_PAGES, headers=headers, json_body=body),
            response=response,
        )
        return result, page_id

    def _headers(self) -> dict[str, str]:
        token = self.settings.notion_api_key or "dry-run"
        return {
            "Authorization": f"Bearer {token}",
            "Notion-Version": self.settings.notion_version,
            "Content-Type": "application/json",
        }

    def _page_body(self, client: Client, checklist: list[ChecklistItem]) -> dict[str, Any]:
        title = f"{client.business_name} - Client Onboarding"
        children: list[dict[str, Any]] = [
            _paragraph(
                f"Package: {client.package_name}. Industry: {client.industry}. "
                f"Contact: {client.contact_name} ({client.contact_email})."
            ),
            _paragraph(f"Stack on this engagement: {stack_summary(client)}."),
        ]
        sections = (
            ("access", "Access", "heading_2"),
            ("assets", "Brand assets", "heading_2"),
            ("handoff", "Prior-agency handoff", "heading_2"),
        )
        for key, heading, _level in sections:
            grouped = [item for item in checklist if item.category == key]
            if not grouped:
                continue
            children.append(_heading(heading))
            children.extend(_todo(item.label, item.completed) for item in grouped)
        if client.notes:
            children.append(_heading("Notes"))
            children.append(_paragraph(client.notes))
        return {
            "parent": {"type": "page_id", "page_id": self.settings.notion_parent_page_id or "NOTION_PARENT_PAGE_ID"},
            "icon": {"type": "emoji", "emoji": "📋"},
            "properties": {"title": {"title": [_rich_text(title)]}},
            "children": children,
        }


def _rich_text(content: str) -> dict[str, Any]:
    return {"type": "text", "text": {"content": content}}


def _heading(content: str) -> dict[str, Any]:
    return {"object": "block", "type": "heading_2", "heading_2": {"rich_text": [_rich_text(content)]}}


def _paragraph(content: str) -> dict[str, Any]:
    return {"object": "block", "type": "paragraph", "paragraph": {"rich_text": [_rich_text(content)]}}


def _todo(content: str, checked: bool) -> dict[str, Any]:
    return {
        "object": "block",
        "type": "to_do",
        "to_do": {"rich_text": [_rich_text(content)], "checked": checked},
    }
