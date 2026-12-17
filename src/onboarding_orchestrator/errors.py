"""Errors raised by the onboarding workflow."""

from __future__ import annotations


class OnboardingError(Exception):
    """Base error for failures while running onboarding."""


class ConfigurationError(OnboardingError):
    """Raised when the selected mode is missing required credentials."""


class IntegrationError(OnboardingError):
    """Raised when a live provider call fails."""

    def __init__(self, provider: str, message: str, status_code: int | None = None) -> None:
        self.provider = provider
        self.status_code = status_code
        super().__init__(f"{provider}: {message}")
