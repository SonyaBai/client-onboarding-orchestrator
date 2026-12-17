"""Repository hygiene for secrets and the portfolio copy."""

from __future__ import annotations

from tests.helpers import ROOT

BANNED = (
    "scale" + " space",
    "home" + " team",
    "son" + "ya",
)
SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    "output",
    "data",
    "dist",
    "build",
    ".mypy_cache",
    ".ruff_cache",
}
TEXT_SUFFIXES = {".py", ".md", ".toml", ".json", ".txt", ".example"}


def test_banned_phrases_are_absent() -> None:
    hits: list[str] = []
    for path in ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(ROOT).parts):
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES and path.name not in {".gitignore", ".env.example"}:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore").casefold()
        for phrase in BANNED:
            if phrase.casefold() in text:
                hits.append(f"{path.relative_to(ROOT)} contains {phrase}")
    assert hits == []


def test_env_is_gitignored_and_example_has_placeholders() -> None:
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    ignored = {line.strip() for line in gitignore.splitlines() if line.strip() and not line.strip().startswith("#")}
    assert ".env" in ignored
    assert "output/" in ignored
    assert "data/state/" in ignored
    example = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "your-ghl-api-key" in example
    assert "xoxb-your-slack-bot-token" in example
    assert "secret_your-notion-integration-token" in example
    assert "sk-ant-your-key" in example
    assert "xai-your-key" in example
    assert ".env.example" not in ignored
