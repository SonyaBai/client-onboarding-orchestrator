"""CLI demo commands used in the quickstart."""

from __future__ import annotations

from typer.testing import CliRunner

from onboarding_orchestrator.cli import app
from tests.helpers import ROOT

runner = CliRunner()


def test_cli_onboard_and_followups(tmp_path) -> None:
    output_dir = tmp_path / "output"
    state_dir = tmp_path / "state"
    common = ["--mode", "demo", "--state-dir", str(state_dir), "--output-dir", str(output_dir)]
    first = runner.invoke(
        app,
        ["onboard", "--client", str(ROOT / "examples" / "sample_servicetitan_client.json"), *common],
    )
    assert first.exit_code == 0, first.output
    assert "Mode: demo" in first.output
    assert "Summit Comfort Heating & Air" in first.output
    assert "Release email: agency_release_email.md" in first.output

    second = runner.invoke(
        app,
        ["onboard", "--client", str(ROOT / "examples" / "sample_modmed_client.json"), *common],
    )
    assert second.exit_code == 0, second.output
    assert "Lakeside Dermatology" in second.output
    assert "Release email" not in second.output

    quiet = runner.invoke(app, ["check-followups", "--mode", "demo", "--state-dir", str(state_dir)])
    assert quiet.exit_code == 0, quiet.output
    assert "No follow-ups are due." in quiet.output

    due = runner.invoke(
        app,
        ["check-followups", "--mode", "demo", "--state-dir", str(state_dir), "--threshold-hours", "0"],
    )
    assert due.exit_code == 0, due.output
    assert "Add a payment method on the Meta ad account" in due.output
    assert "Grant ModMed access for scheduling integration" in due.output
    assert "Summit Comfort Heating & Air" in due.output
    assert "Lakeside Dermatology" in due.output
