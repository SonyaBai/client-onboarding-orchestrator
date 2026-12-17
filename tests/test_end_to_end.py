"""Demo-mode runs for both sample clients."""

from __future__ import annotations

import json
from pathlib import Path

from onboarding_orchestrator.orchestrator import OnboardingOrchestrator
from tests.helpers import FOLDER_NAMES, make_settings

EXPECTED_ACTIONS = [
    "upsert_contact",
    "create_pipeline_record",
    "build_manifest",
    "create_onboarding_page",
    "create_channel",
    "invite_members",
    "invite_guests",
    "post_checklist",
    "pin_checklist",
]


def _block_http(monkeypatch) -> None:
    def explode(*_args, **_kwargs):
        raise AssertionError("demo mode called an external API")

    monkeypatch.setattr("onboarding_orchestrator.integrations.http.send_json", explode)


def test_servicetitan_demo_run(monkeypatch, orchestrator, servicetitan_client) -> None:
    _block_http(monkeypatch)
    result = orchestrator.run(servicetitan_client)

    assert result.mode == "demo"
    assert result.generation_method == "template"
    assert result.slack_channel.startswith("#client-summit-comfort-heating-air")
    assert result.ghl_contact_id is not None and result.ghl_contact_id.startswith("dryrun-contact-")
    assert result.release_email
    assert [entry.action for entry in result.integration_log] == EXPECTED_ACTIONS
    assert all(entry.dry_run for entry in result.integration_log)

    output = Path(result.output_dir)
    assert (output / "welcome_email.md").is_file()
    assert (output / "access_guide.md").is_file()
    assert (output / "agency_release_email.md").is_file()
    assert (output / "dry_run_log.json").is_file()
    assert (output / "asset_manifest.json").is_file()
    assert Path(result.state_path).is_file()

    assert [folder.name for folder in result.asset_manifest.folders] == FOLDER_NAMES
    contact = result.integration_log[0].request["json"]
    assert contact["email"] == "jordan.hale@summitcomfort.example"
    assert contact["companyName"] == "Summit Comfort Heating & Air"
    assert result.integration_log[0].request["headers"]["Authorization"] == "***"

    notion = json.dumps(next(entry.request["json"] for entry in result.integration_log if entry.action == "create_onboarding_page"))
    assert "ServiceTitan" in notion
    assert "Prior-agency handoff" in notion
    assert "Grant Google Business Profile (GMB) manager access" in notion

    slack_text = next(entry.request["json"]["text"] for entry in result.integration_log if entry.action == "post_checklist")
    assert "Prior-agency handoff" in slack_text
    assert "ServiceTitan" in slack_text
    assert result.slack_channel in slack_text


def test_modmed_demo_run(monkeypatch, orchestrator, modmed_client) -> None:
    _block_http(monkeypatch)
    result = orchestrator.run(modmed_client)

    assert result.mode == "demo"
    assert result.release_email is None
    assert not (Path(result.output_dir) / "agency_release_email.md").exists()
    assert result.slack_channel.startswith("#client-lakeside-dermatology")
    assert all(item.category != "handoff" for item in result.checklist)
    assert all(entry.dry_run for entry in result.integration_log)

    notion = json.dumps(next(entry.request["json"] for entry in result.integration_log if entry.action == "create_onboarding_page"))
    slack_text = next(entry.request["json"]["text"] for entry in result.integration_log if entry.action == "post_checklist")
    for blob in (notion, slack_text, result.welcome_email, result.access_guide):
        assert "ModMed" in blob
        assert "ServiceTitan" not in blob
        assert "Google Business Profile" not in blob
        assert "Prior-agency" not in blob


def test_demo_redacts_tokens_and_stays_on_templates(tmp_path, servicetitan_client) -> None:
    settings = make_settings(
        tmp_path,
        ghl_api_key="ghl-super-secret",
        slack_bot_token="xoxb-super-secret",
        notion_api_key="ntn-super-secret",
        anthropic_api_key="sk-ant-super-secret",
    )
    result = OnboardingOrchestrator(settings).run(servicetitan_client)
    dumped = result.model_dump_json()
    log_text = (Path(result.output_dir) / "dry_run_log.json").read_text(encoding="utf-8")
    for secret in ("ghl-super-secret", "xoxb-super-secret", "ntn-super-secret", "sk-ant-super-secret"):
        assert secret not in dumped
        assert secret not in log_text
    assert result.generation_method == "template"


def test_rerun_keeps_completion_and_original_age(orchestrator, servicetitan_client) -> None:
    first = orchestrator.run(servicetitan_client)
    orchestrator.set_item_completed(first.client_id, "logo_files", True)
    stored = orchestrator.store.get(first.client_id)
    assert stored is not None
    original = next(item for item in stored.checklist if item.id == "logo_files")

    second = orchestrator.run(servicetitan_client)
    again = next(item for item in second.checklist if item.id == "logo_files")
    assert again.completed is True
    assert again.created_at == original.created_at
