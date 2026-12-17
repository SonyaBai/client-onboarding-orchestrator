"""HTTP helper for live provider calls, plus redacted request records for logs."""

from __future__ import annotations

import time
from typing import Any

import httpx

from onboarding_orchestrator.errors import IntegrationError

_RETRY_STATUSES = {429, 500, 502, 503, 504}
_SECRET_HEADER_MARKERS = ("authorization", "token", "secret", "key")


def redact_headers(headers: dict[str, str]) -> dict[str, str]:
    redacted: dict[str, str] = {}
    for key, value in headers.items():
        lowered = key.lower()
        if any(marker in lowered for marker in _SECRET_HEADER_MARKERS):
            redacted[key] = "***"
        else:
            redacted[key] = value
    return redacted


def request_record(
    *,
    method: str,
    url: str,
    headers: dict[str, str],
    json_body: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    record: dict[str, Any] = {
        "method": method,
        "url": url,
        "headers": redact_headers(headers),
    }
    if params:
        record["params"] = params
    if json_body is not None:
        record["json"] = json_body
    return record


def send_json(
    *,
    method: str,
    url: str,
    headers: dict[str, str],
    json_body: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
    timeout: float = 30.0,
    provider: str,
) -> dict[str, Any]:
    """Send one JSON request and return the decoded object.

    Transport errors and common upstream failures are retried once.
    """
    response: httpx.Response | None = None
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            with httpx.Client(timeout=timeout) as client:
                response = client.request(method, url, headers=headers, json=json_body, params=params)
        except httpx.HTTPError as exc:
            last_error = exc
            if attempt == 0:
                time.sleep(0.4)
                continue
            raise IntegrationError(provider, f"Request to {url} failed: {exc}") from exc
        if response.status_code in _RETRY_STATUSES and attempt == 0:
            time.sleep(0.4)
            continue
        break

    if response is None:
        raise IntegrationError(provider, f"Request to {url} failed: {last_error}")

    body = _decode(response)
    if response.status_code >= 400:
        detail = _truncate(body)
        raise IntegrationError(
            provider,
            f"{method} {url} returned HTTP {response.status_code}: {detail}",
            status_code=response.status_code,
        )
    if not isinstance(body, dict):
        return {"data": body}
    return body


def _decode(response: httpx.Response) -> Any:
    content_type = response.headers.get("content-type", "")
    if "json" not in content_type.lower():
        return {"raw": response.text[:2000]}
    try:
        return response.json()
    except ValueError:
        return {"raw": response.text[:2000]}


def _truncate(body: Any, limit: int = 500) -> str:
    text = str(body)
    if len(text) <= limit:
        return text
    return text[:limit] + "..."
