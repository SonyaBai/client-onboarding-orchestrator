"""Pytest fixtures for demo-mode onboarding runs."""

from __future__ import annotations

from pathlib import Path

import pytest

from onboarding_orchestrator.models import Client
from onboarding_orchestrator.orchestrator import OnboardingOrchestrator
from tests.helpers import load_example, make_settings


@pytest.fixture
def settings(tmp_path: Path):
    return make_settings(tmp_path)


@pytest.fixture
def orchestrator(settings) -> OnboardingOrchestrator:
    return OnboardingOrchestrator(settings)


@pytest.fixture
def servicetitan_client() -> Client:
    return load_example("sample_servicetitan_client.json")


@pytest.fixture
def modmed_client() -> Client:
    return load_example("sample_modmed_client.json")
