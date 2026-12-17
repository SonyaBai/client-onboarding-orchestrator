"""Live mode builds real request payloads and refuses to run without credentials."""

from __future__ import annotations

from pathlib import Path

import pytest

from onboarding_orchestrator.errors import ConfigurationError
from onboarding_orchestrator.orchestrator import OnboardingOrchestrator
from tests.helpers import SECRET_ENV_VARS, make_settings


def test_live_mode_requires_credentials(monkeypatch, tmp_path, servicetitan_client) -> None:
    for name in SECRET_ENV_VARS:
        monkeypatch.delenv(name, raising=False)

    def explode(*_args, **_kwargs):
        raise AssertionError("live mode should stop before any HTTP call when credentials are missing")

    monkeypatch.setattr("onboarding_orchestrator.integrations.http.send_json", explode)
    settings = make_settings(tmp_path, mode="live")
    with pytest.raises(ConfigurationError) as exc:
        OnboardingOrchestrator(settings).run(servicetitan_client)
    message = str(exc.value)
    for name in ("GHL_API_KEY", "GHL_LOCATION_ID", "GHL_PIPELINE_ID", "SLACK_BOT_TOKEN", "NOTION_API_KEY", "NOTION_PARENT_PAGE_ID"):
        assert name in message


def test_live_mode_sends_provider_payloads(monkeypatch, tmp_path, servicetitan_client) -> None:
    settings = make_settings(
        tmp_path,
        mode="live",
        ghl_api_key="ghl-secret-key",
        ghl_location_id="loc_123",
        ghl_pipeline_id="pipe_123",
        ghl_pipeline_stage_id="stage_123",
        slack_bot_token="xoxb-secret-token",
        slack_team_member_ids="U_TEAM_1,U_TEAM_2",
        slack_guest_emails="guest.one@example.com",
        notion_api_key="ntn_secret",
        notion_parent_page_id="page_parent_123",
        ai_provider="template",
        onboarding_contact_email="access@example.com",
    )
    calls: list[dict] = []

    def fake_send(*, method, url, headers, json_body=None, params=None, timeout=30.0, provider):
        calls.append(
            {
                "method": method,
                "url": url,
                "headers": headers,
                "json": json_body,
                "params": params,
                "provider": provider,
            }
        )
        if url.endswith("/contacts/upsert"):
            return {"contact": {"id": "contact-1"}}
        if url.endswith("/opportunities/"):
            return {"opportunity": {"id": "opp-1"}}
        if url.endswith("/conversations.create"):
            return {"ok": True, "channel": {"id": "C123", "name": "client-demo"}}
        if url.endswith("/conversations.invite") or url.endswith("/conversations.inviteShared") or url.endswith("/pins.add"):
            return {"ok": True}
        if url.endswith("/chat.postMessage"):
            return {"ok": True, "ts": "111.222", "channel": "C123"}
        if url.endswith("/v1/pages"):
            return {"id": "page-1", "url": "https://www.notion.so/page-1"}
        raise AssertionError(url)

    monkeypatch.setattr("onboarding_orchestrator.integrations.http.send_json", fake_send)
    result = OnboardingOrchestrator(settings).run(servicetitan_client)

    assert result.mode == "live"
    assert result.generation_method == "template"
    assert result.ghl_contact_id == "contact-1"
    assert result.ghl_opportunity_id == "opp-1"
    assert result.notion_page_id == "page-1"
    assert all(entry.dry_run is False for entry in result.integration_log)
    assert "access@example.com" in result.access_guide
    assert (Path(result.output_dir) / "integration_log.json").is_file()

    upsert = next(call for call in calls if call["url"].endswith("/contacts/upsert"))
    assert upsert["method"] == "POST"
    assert upsert["headers"]["Authorization"] == "Bearer ghl-secret-key"
    assert upsert["headers"]["Version"] == "2021-07-28"
    assert upsert["json"]["email"] == "jordan.hale@summitcomfort.example"
    assert upsert["json"]["locationId"] == "loc_123"

    opportunity = next(call for call in calls if call["url"].endswith("/opportunities/"))
    assert opportunity["json"]["pipelineId"] == "pipe_123"
    assert opportunity["json"]["pipelineStageId"] == "stage_123"
    assert opportunity["json"]["contactId"] == "contact-1"

    invite = next(call for call in calls if call["url"].endswith("/conversations.invite"))
    assert invite["json"]["users"] == "U_TEAM_1,U_TEAM_2"
    guests = next(call for call in calls if call["url"].endswith("/conversations.inviteShared"))
    assert guests["json"]["emails"] == ["guest.one@example.com"]
    posted = next(call for call in calls if call["url"].endswith("/chat.postMessage"))
    assert "ServiceTitan" in posted["json"]["text"]
    assert posted["headers"]["Authorization"] == "Bearer xoxb-secret-token"

    notion = next(call for call in calls if call["url"].endswith("/v1/pages"))
    assert notion["headers"]["Authorization"] == "Bearer ntn_secret"
    assert notion["headers"]["Notion-Version"] == "2022-06-28"
    assert notion["json"]["parent"]["page_id"] == "page_parent_123"
    assert "Prior-agency handoff" in str(notion["json"])

    logged = Path(result.output_dir, "integration_log.json").read_text(encoding="utf-8")
    for secret in ("ghl-secret-key", "xoxb-secret-token", "ntn_secret"):
        assert secret not in logged
        assert secret not in result.model_dump_json()


def test_mode_resolution(monkeypatch, tmp_path) -> None:
    for name in SECRET_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    from onboarding_orchestrator.config import Settings

    unset = Settings(_env_file=None)
    assert unset.resolved_mode() == "demo"
    assert unset.resolved_ai_provider() == "template"

    ready = make_settings(
        tmp_path,
        mode=None,
        ghl_api_key="k",
        ghl_location_id="l",
        ghl_pipeline_id="p",
        slack_bot_token="s",
        notion_api_key="n",
        notion_parent_page_id="page",
        anthropic_api_key=None,
        xai_api_key="xai-key",
        ai_provider="auto",
    )
    assert ready.resolved_mode() == "live"
    assert ready.resolved_ai_provider() == "xai"
