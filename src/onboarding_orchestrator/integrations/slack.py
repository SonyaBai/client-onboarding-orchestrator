"""Slack channel, invites, checklist message, and pin."""

from __future__ import annotations

from typing import Any

from onboarding_orchestrator.config import Settings
from onboarding_orchestrator.errors import IntegrationError
from onboarding_orchestrator.integrations import http as http_client
from onboarding_orchestrator.models import ChecklistItem, Client, IntegrationResult

SLACK_API = "https://slack.com/api"
_SECTION_LIMIT = 3000


class SlackIntegration:
    """Open #client-<slug>, invite the configured people, and pin the checklist."""

    def __init__(self, settings: Settings, dry_run: bool) -> None:
        self.settings = settings
        self.dry_run = dry_run

    def provision(
        self,
        client: Client,
        client_id: str,
        checklist: list[ChecklistItem],
    ) -> tuple[list[IntegrationResult], str]:
        channel_name = channel_name_for(client_id)
        display = f"#{channel_name}"
        headers = self._headers()
        create_body = {"name": channel_name, "is_private": self.settings.slack_channel_private}
        create_url = f"{SLACK_API}/conversations.create"

        if self.dry_run:
            channel_id = f"dryrun-channel-{client_id}"
            create_response: dict[str, Any] = {
                "ok": True,
                "dry_run": True,
                "channel": {"id": channel_id, "name": channel_name},
            }
        else:
            create_response = http_client.send_json(
                method="POST",
                url=create_url,
                headers=headers,
                json_body=create_body,
                provider="slack",
            )
            _raise_if_slack_error(create_response, "conversations.create")
            channel_id = str((create_response.get("channel") or {}).get("id") or "")
            if not channel_id:
                raise IntegrationError("slack", "conversations.create did not return a channel id.")

        results = [
            IntegrationResult(
                provider="slack",
                action="create_channel",
                dry_run=self.dry_run,
                summary=f"Create {display} for {client.business_name}.",
                request=http_client.request_record(method="POST", url=create_url, headers=headers, json_body=create_body),
                response=create_response,
            )
        ]

        member_ids = self.settings.team_member_ids()
        guest_emails = self.settings.guest_emails()
        results.append(self._invite_members(headers, channel_id, member_ids))
        results.append(self._invite_guests(headers, channel_id, guest_emails))

        message = format_checklist_message(client, checklist, display)
        post_body = {"channel": channel_id, "text": message, "blocks": _blocks(message)}
        post_url = f"{SLACK_API}/chat.postMessage"
        if self.dry_run:
            ts = "1700000000.000100"
            post_response: dict[str, Any] = {"ok": True, "dry_run": True, "channel": channel_id, "ts": ts}
        else:
            post_response = http_client.send_json(
                method="POST",
                url=post_url,
                headers=headers,
                json_body=post_body,
                provider="slack",
            )
            _raise_if_slack_error(post_response, "chat.postMessage")
            ts = str(post_response.get("ts") or "")
            if not ts:
                raise IntegrationError("slack", "chat.postMessage did not return a timestamp to pin.")

        results.append(
            IntegrationResult(
                provider="slack",
                action="post_checklist",
                dry_run=self.dry_run,
                summary=f"Post the onboarding checklist in {display}.",
                request=http_client.request_record(method="POST", url=post_url, headers=headers, json_body=post_body),
                response=post_response,
            )
        )

        pin_body = {"channel": channel_id, "timestamp": ts}
        pin_url = f"{SLACK_API}/pins.add"
        if self.dry_run:
            pin_response: dict[str, Any] = {"ok": True, "dry_run": True}
        else:
            pin_response = http_client.send_json(
                method="POST",
                url=pin_url,
                headers=headers,
                json_body=pin_body,
                provider="slack",
            )
            _raise_if_slack_error(pin_response, "pins.add")
        results.append(
            IntegrationResult(
                provider="slack",
                action="pin_checklist",
                dry_run=self.dry_run,
                summary=f"Pin the onboarding checklist in {display}.",
                request=http_client.request_record(method="POST", url=pin_url, headers=headers, json_body=pin_body),
                response=pin_response,
            )
        )
        return results, display

    def _headers(self) -> dict[str, str]:
        token = self.settings.slack_bot_token or "dry-run"
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json; charset=utf-8",
        }

    def _invite_members(
        self,
        headers: dict[str, str],
        channel_id: str,
        member_ids: list[str],
    ) -> IntegrationResult:
        body = {"channel": channel_id, "users": ",".join(member_ids)}
        url = f"{SLACK_API}/conversations.invite"
        if not member_ids:
            response: dict[str, Any] = {"skipped": True, "reason": "No team member ids are configured."}
        elif self.dry_run:
            response = {"ok": True, "dry_run": True, "invited": member_ids}
        else:
            response = http_client.send_json(method="POST", url=url, headers=headers, json_body=body, provider="slack")
            _raise_if_slack_error(response, "conversations.invite")
        summary = (
            f"Invite {len(member_ids)} team member(s) to the client channel."
            if member_ids
            else "No Slack team members are configured. The invite payload is recorded with an empty audience."
        )
        return IntegrationResult(
            provider="slack",
            action="invite_members",
            dry_run=self.dry_run,
            summary=summary,
            request=http_client.request_record(method="POST", url=url, headers=headers, json_body=body),
            response=response,
        )

    def _invite_guests(
        self,
        headers: dict[str, str],
        channel_id: str,
        guest_emails: list[str],
    ) -> IntegrationResult:
        body = {"channel": channel_id, "emails": guest_emails, "external_limited": False}
        url = f"{SLACK_API}/conversations.inviteShared"
        if not guest_emails:
            response: dict[str, Any] = {"skipped": True, "reason": "No guest emails are configured."}
        elif self.dry_run:
            response = {"ok": True, "dry_run": True, "invited": guest_emails}
        else:
            response = http_client.send_json(method="POST", url=url, headers=headers, json_body=body, provider="slack")
            _raise_if_slack_error(response, "conversations.inviteShared")
        summary = (
            f"Invite {len(guest_emails)} guest(s) to the client channel."
            if guest_emails
            else "No Slack guests are configured. The invite payload is recorded with an empty audience."
        )
        return IntegrationResult(
            provider="slack",
            action="invite_guests",
            dry_run=self.dry_run,
            summary=summary,
            request=http_client.request_record(method="POST", url=url, headers=headers, json_body=body),
            response=response,
        )


def channel_name_for(client_id: str) -> str:
    """Slack channel names are lowercase and at most 80 characters."""
    name = f"client-{client_id}".lower()
    cleaned = []
    previous_dash = False
    for char in name:
        if char.isalnum():
            cleaned.append(char)
            previous_dash = False
        elif not previous_dash:
            cleaned.append("-")
            previous_dash = True
    return "".join(cleaned).strip("-")[:80]


def format_checklist_message(client: Client, checklist: list[ChecklistItem], channel: str) -> str:
    lines = [
        f"Onboarding checklist for {client.business_name}",
        f"Channel: {channel}",
        f"Primary contact: {client.contact_name} ({client.contact_email})",
        f"Package: {client.package_name}",
        "",
    ]
    groups = (
        ("access", "Access"),
        ("assets", "Brand assets"),
        ("handoff", "Prior-agency handoff"),
    )
    for key, title in groups:
        grouped = [item for item in checklist if item.category == key]
        if not grouped:
            continue
        lines.append(title)
        for item in grouped:
            mark = "x" if item.completed else " "
            lines.append(f"- [{mark}] {_escape(item.label)}")
        lines.append("")
    lines.append("Pinned so the open items stay visible while onboarding is in progress.")
    return "\n".join(lines).strip() + "\n"


def _blocks(message: str) -> list[dict[str, Any]]:
    chunks: list[str] = []
    current = ""
    for line in message.splitlines(keepends=True):
        if len(current) + len(line) > _SECTION_LIMIT and current:
            chunks.append(current)
            current = line
        else:
            current += line
    if current:
        chunks.append(current)
    return [
        {"type": "section", "text": {"type": "mrkdwn", "text": chunk}}
        for chunk in chunks
    ]


def _escape(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _raise_if_slack_error(payload: dict[str, Any], action: str) -> None:
    if payload.get("ok", True) is False:
        error = payload.get("error") or "unknown_error"
        raise IntegrationError("slack", f"{action} failed: {error}")
