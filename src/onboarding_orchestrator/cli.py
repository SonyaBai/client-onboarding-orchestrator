"""Command line entry points for onboarding and follow-up checks."""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Annotated, Optional

import typer
from pydantic import ValidationError

from onboarding_orchestrator.config import load_settings
from onboarding_orchestrator.errors import ConfigurationError, IntegrationError
from onboarding_orchestrator.models import Client
from onboarding_orchestrator.orchestrator import OnboardingOrchestrator

app = typer.Typer(
    help="Onboarding automation for digital marketing client services.",
    no_args_is_help=True,
    add_completion=False,
    pretty_exceptions_show_locals=False,
)


@app.command("onboard")
def onboard_cmd(
    client: Annotated[
        Path,
        typer.Option("--client", "-c", exists=True, dir_okay=False, readable=True, help="Path to a client JSON file."),
    ],
    mode: Annotated[Optional[str], typer.Option("--mode", help="demo or live. Defaults from .env, then from which keys are set.")] = None,
    output_dir: Annotated[Optional[Path], typer.Option("--output-dir", help="Where packet files are written.")] = None,
    state_dir: Annotated[Optional[Path], typer.Option("--state-dir", help="Where checklist state is stored.")] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Print the full result as JSON.")] = False,
) -> None:
    """Run onboarding for one signed client."""
    _configure_logging()
    record = _load_client(client)
    try:
        settings = load_settings(mode=mode, output_dir=output_dir, state_dir=state_dir)
        result = OnboardingOrchestrator(settings).run(record)
    except (ConfigurationError, IntegrationError) as exc:
        _fail(exc)
        return
    if json_output:
        typer.echo(result.model_dump_json(indent=2))
        return
    typer.echo(f"Mode: {result.mode}")
    typer.echo(f"Client: {result.business_name} ({result.client_id})")
    typer.echo(f"Slack: {result.slack_channel}")
    typer.echo(f"Checklist items: {len(result.checklist)}")
    typer.echo(f"Packet: {result.generation_method}")
    typer.echo(f"Output: {result.output_dir}")
    typer.echo(f"State: {result.state_path}")
    if result.release_email:
        typer.echo("Release email: agency_release_email.md")


@app.command("check-followups")
def check_followups_cmd(
    mode: Annotated[Optional[str], typer.Option("--mode", help="demo or live. The check reads local state either way.")] = None,
    threshold_hours: Annotated[
        Optional[float],
        typer.Option("--threshold-hours", help="Include incomplete items open at least this long. Default is 48."),
    ] = None,
    state_dir: Annotated[Optional[Path], typer.Option("--state-dir", help="Checklist state directory.")] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Print the report as JSON.")] = False,
) -> None:
    """Draft follow-ups that name only incomplete items past the threshold."""
    _configure_logging()
    try:
        settings = load_settings(mode=mode, state_dir=state_dir)
        report = OnboardingOrchestrator(settings).check_followups(threshold_hours)
    except (ConfigurationError, IntegrationError, ValueError) as exc:
        _fail(exc)
        return
    if json_output:
        typer.echo(report.model_dump_json(indent=2))
        return
    typer.echo(f"Checked {report.clients_checked} client(s) at a {report.threshold_hours:g}-hour threshold.")
    if report.skipped:
        typer.echo(f"Skipped {len(report.skipped)} unreadable state file(s).")
    if not report.nudges:
        typer.echo("No follow-ups are due.")
        return
    for nudge in report.nudges:
        typer.echo("")
        typer.echo(f"{nudge.business_name} <{nudge.contact_email}>")
        typer.echo(f"Subject: {nudge.subject}")
        for label in nudge.missing_items:
            typer.echo(f"- {label}")


@app.command("mark-complete")
def mark_complete_cmd(
    client_id: Annotated[str, typer.Option("--client-id", help="Client id from the onboarding run.")],
    item_id: Annotated[str, typer.Option("--item-id", help="Checklist item id, such as meta_payment_method.")],
    incomplete: Annotated[bool, typer.Option("--incomplete", help="Mark the item open again.")] = False,
    state_dir: Annotated[Optional[Path], typer.Option("--state-dir")] = None,
    mode: Annotated[Optional[str], typer.Option("--mode")] = None,
) -> None:
    """Update one saved checklist item."""
    _configure_logging()
    try:
        settings = load_settings(mode=mode, state_dir=state_dir)
        item = OnboardingOrchestrator(settings).set_item_completed(client_id, item_id, not incomplete)
    except (ConfigurationError, KeyError, ValueError) as exc:
        _fail(exc)
        return
    status = "complete" if item.completed else "open"
    typer.echo(f"{item.id} is {status}: {item.label}")


@app.command("serve")
def serve_cmd(
    host: Annotated[str, typer.Option("--host")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port")] = 8000,
    mode: Annotated[Optional[str], typer.Option("--mode", help="demo or live for this server process.")] = None,
) -> None:
    """Serve the webhook and follow-up API."""
    import uvicorn

    from onboarding_orchestrator.api import create_app

    _configure_logging()
    try:
        settings = load_settings(mode=mode)
    except ConfigurationError as exc:
        _fail(exc)
        return
    uvicorn.run(create_app(settings), host=host, port=port)


def onboard_entry() -> None:
    """Console script: `onboard --client ...`."""
    app(["onboard", *sys.argv[1:]])


def check_followups_entry() -> None:
    """Console script: `check-followups`."""
    app(["check-followups", *sys.argv[1:]])


def main() -> None:
    app()


def _load_client(path: Path) -> Client:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        typer.echo(f"Could not read client JSON: {exc}", err=True)
        raise typer.Exit(code=2) from exc
    try:
        return Client.model_validate(payload)
    except ValidationError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(code=2) from exc


def _fail(exc: Exception) -> None:
    if isinstance(exc, KeyError):
        missing = str(exc.args[0]) if exc.args else "record"
        typer.echo(f"Not found: {missing}", err=True)
        raise typer.Exit(code=2)
    typer.echo(str(exc), err=True)
    code = 2 if isinstance(exc, (ConfigurationError, ValueError)) else 1
    raise typer.Exit(code=code)


def _configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
