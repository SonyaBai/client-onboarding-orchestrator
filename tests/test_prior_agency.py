"""Prior-agency release email and handoff tasks are conditional."""

from __future__ import annotations

from onboarding_orchestrator.ai_generator import render_access_guide, render_release_email
from onboarding_orchestrator.models import Client, PreviousAgency, TechStack

HANDOFF_IDS = {
    "handoff_release_email",
    "handoff_meta",
    "handoff_social",
    "handoff_gmb",
    "handoff_creatives",
}


def test_release_email_and_tasks_for_previous_agency(orchestrator, servicetitan_client) -> None:
    result = orchestrator.run(servicetitan_client)
    email = result.release_email or ""
    for phrase in (
        "Meta Business Manager",
        "Ad Account",
        "Facebook Page",
        "Instagram",
        "Google Business Profile",
        "Logo files",
        "Brand Guidelines",
        "Photos",
        "Videos",
        "Other Marketing Materials",
        "Northwind Digital Partners",
        "Alex Rivera",
        "alex.rivera@northwind.example",
        "Summit Comfort Heating & Air",
    ):
        assert phrase in email
    assert HANDOFF_IDS <= {item.id for item in result.checklist}
    notion = next(entry for entry in result.integration_log if entry.provider == "notion")
    slack = next(entry for entry in result.integration_log if entry.action == "post_checklist")
    assert "Send the agency release and asset handoff email" in str(notion.request)
    assert "Send the agency release and asset handoff email" in slack.request["json"]["text"]


def test_no_release_email_without_previous_agency(orchestrator, modmed_client) -> None:
    result = orchestrator.run(modmed_client)
    assert result.release_email is None
    assert HANDOFF_IDS.isdisjoint({item.id for item in result.checklist})


def test_release_email_requests_profile_access_even_when_package_has_no_gmb() -> None:
    client = Client(
        business_name="Harbor Dental Studio",
        contact_name="Morgan Ellis",
        contact_email="morgan.ellis@harbordental.example",
        industry="Dental practice",
        package_name="Social starter",
        tech_stack=TechStack(
            meta_ads=True,
            facebook_page=True,
            instagram=True,
            google_business_profile=False,
            scheduling_tool=None,
        ),
        previous_agency=PreviousAgency(
            has_previous_agency=True,
            agency_name="Paper Lantern Media",
            contact_name="Sam Quinn",
            contact_email="sam.quinn@paperlantern.example",
        ),
    )
    email = render_release_email(client, "access@example.com", "Client Onboarding") or ""
    guide = render_access_guide(client, "access@example.com", "Client Onboarding")
    assert "Google Business Profile" in email
    assert "Paper Lantern Media" in email
    assert "access@example.com" in email
    assert "## Google Business Profile (GMB)" not in guide
    assert "## Prior-agency release" in guide
    assert "Google Business Profile" in guide
