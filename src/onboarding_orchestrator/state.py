"""JSON checklist store under data/state."""

from __future__ import annotations

from pathlib import Path

from onboarding_orchestrator.models import OnboardingState
from onboarding_orchestrator.textutil import safe_token


class StateStore:
    """One JSON file per client. Writes are replaced atomically."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory

    def path_for(self, client_id: str) -> Path:
        return self.directory / f"{safe_token(client_id)}.json"

    def save(self, state: OnboardingState) -> Path:
        path = self.path_for(state.client_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(state.model_dump_json(indent=2) + "\n", encoding="utf-8")
        temporary.replace(path)
        return path

    def get(self, client_id: str) -> OnboardingState | None:
        path = self.path_for(client_id)
        if not path.exists():
            return None
        return OnboardingState.model_validate_json(path.read_text(encoding="utf-8"))

    def load_all(self) -> tuple[list[OnboardingState], list[str]]:
        if not self.directory.exists():
            return [], []
        states: list[OnboardingState] = []
        skipped: list[str] = []
        for path in sorted(self.directory.glob("*.json")):
            try:
                states.append(OnboardingState.model_validate_json(path.read_text(encoding="utf-8")))
            except (OSError, ValueError) as exc:
                skipped.append(f"{path.name}: {exc.__class__.__name__}")
        return states, skipped
