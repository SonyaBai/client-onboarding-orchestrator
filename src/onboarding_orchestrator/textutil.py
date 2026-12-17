"""Small text helpers shared by the workflow."""

from __future__ import annotations

import hashlib
import re


def slugify(value: str, max_length: int = 60) -> str:
    """Turn a business name into a lowercase hyphenated token."""
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    return (slug[:max_length].strip("-")) or "client"


def safe_token(value: str, max_length: int = 120) -> str:
    """Restrict an identifier to characters that are safe in file names."""
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip(".-")
    if not cleaned:
        raise ValueError("identifier is empty")
    return cleaned[:max_length]


def default_client_id(business_name: str, contact_email: str) -> str:
    """Stable id derived from the business name and contact email."""
    digest = hashlib.sha256(contact_email.strip().lower().encode("utf-8")).hexdigest()[:8]
    return safe_token(f"{slugify(business_name)}-{digest}")


def split_name(full_name: str) -> tuple[str, str]:
    parts = full_name.split()
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " ".join(parts[1:])


def csv_values(raw: str | None) -> list[str]:
    if not raw:
        return []
    return [part.strip() for part in raw.split(",") if part.strip()]
