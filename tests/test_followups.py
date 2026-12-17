"""48-hour follow-ups name only the incomplete items that are overdue."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest


def test_nudge_lists_only_overdue_incomplete_items(orchestrator, servicetitan_client) -> None:
    result = orchestrator.run(servicetitan_client)
    state = orchestrator.store.get(result.client_id)
    assert state is not None
    now = datetime.now(timezone.utc)
    revised = []
    for item in state.checklist:
        if item.id == "meta_payment_method":
            created = now - timedelta(hours=72)
            completed = False
        elif item.id == "gmb_manager_access":
            created = now - timedelta(hours=48)
            completed = False
        elif item.id == "facebook_page_access":
            created = now - timedelta(hours=47)
            completed = False
        elif item.id == "logo_files":
            created = now - timedelta(hours=72)
            completed = True
        else:
            created = now - timedelta(hours=1)
            completed = False
        revised.append(
            item.model_copy(
                update={
                    "created_at": created,
                    "completed": completed,
                    "completed_at": now if completed else None,
                }
            )
        )
    orchestrator.store.save(state.model_copy(update={"checklist": revised, "updated_at": now}))

    report = orchestrator.check_followups()
    labels = {item.id: item.label for item in result.checklist}
    expected = [labels["meta_payment_method"], labels["gmb_manager_access"]]

    assert report.threshold_hours == 48
    assert report.clients_checked == 1
    assert len(report.nudges) == 1
    nudge = report.nudges[0]
    assert nudge.missing_items == expected
    bullets = [line[2:] for line in nudge.body.splitlines() if line.startswith("- ")]
    assert bullets == expected
    assert "payment method" in expected[0].lower()
    assert "Google Business Profile (GMB)" in expected[1]
    for item in result.checklist:
        if item.id not in {"meta_payment_method", "gmb_manager_access"}:
            assert item.label not in nudge.missing_items
            assert f"- {item.label}" not in nudge.body


def test_threshold_zero_lists_open_items_and_skips_completed(orchestrator, modmed_client) -> None:
    result = orchestrator.run(modmed_client)
    orchestrator.set_item_completed(result.client_id, "photos", True)
    report = orchestrator.check_followups(threshold_hours=0)
    open_labels = [item.label for item in result.checklist if item.id != "photos"]
    assert len(report.nudges) == 1
    assert report.nudges[0].missing_items == open_labels
    assert "Upload Photos" not in report.nudges[0].missing_items


def test_empty_state_has_no_nudges(orchestrator) -> None:
    report = orchestrator.check_followups()
    assert report.clients_checked == 0
    assert report.nudges == []


def test_negative_threshold_is_rejected(orchestrator) -> None:
    with pytest.raises(ValueError):
        orchestrator.check_followups(threshold_hours=-1)
