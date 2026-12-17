"""Access guides include only the systems on the client's package."""

from __future__ import annotations

from onboarding_orchestrator.ai_generator import render_access_guide, render_welcome_email
from onboarding_orchestrator.models import Client, TechStack
from tests.helpers import FOLDER_NAMES


def test_servicetitan_packet_includes_gmb_and_scheduling(orchestrator, servicetitan_client) -> None:
    result = orchestrator.run(servicetitan_client)
    guide = result.access_guide
    welcome = result.welcome_email

    assert "## Meta Ads, Facebook Page, and Instagram" in guide
    assert "## Google Business Profile (GMB)" in guide
    assert "## ServiceTitan" in guide
    assert "## Brand asset uploads" in guide
    assert "## Prior-agency release" in guide
    assert "payment method" in guide.lower()
    assert "ModMed" not in guide
    assert "ModMed" not in welcome
    for name in FOLDER_NAMES:
        assert name in guide

    assert "Summit Comfort Heating & Air" in welcome
    assert "Jordan Hale" in welcome
    assert "ServiceTitan" in welcome
    assert "Google Business Profile (GMB)" in welcome
    assert "Northwind Digital Partners" in welcome


def test_modmed_packet_omits_gmb_and_other_scheduling_tools(orchestrator, modmed_client) -> None:
    result = orchestrator.run(modmed_client)
    guide = result.access_guide
    welcome = result.welcome_email

    assert "## ModMed" in guide
    assert "clinical chart" in guide.lower()
    assert "payment method" in guide.lower()
    assert "## Brand asset uploads" in guide
    assert "ServiceTitan" not in guide
    assert "Google Business Profile" not in guide
    assert "GMB" not in guide
    assert "## Prior-agency release" not in guide
    for name in FOLDER_NAMES:
        assert name in guide

    assert "Lakeside Dermatology" in welcome
    assert "Avery Chen" in welcome
    assert "ModMed" in welcome
    assert "ServiceTitan" not in welcome
    assert "Google Business Profile" not in welcome
    assert "previous" not in welcome.lower()


def test_custom_scheduling_tool_gets_a_generic_section() -> None:
    client = Client(
        business_name="Bright Pane Window Washing",
        contact_name="Riley Cho",
        contact_email="riley.cho@brightpane.example",
        industry="Home services - exterior cleaning",
        package_name="Meta Ads starter",
        tech_stack=TechStack(
            meta_ads=True,
            facebook_page=False,
            instagram=False,
            google_business_profile=False,
            scheduling_tool="jobber",
            scheduling_tool_label="Jobber",
        ),
    )
    guide = render_access_guide(client, None, "Client Onboarding")
    welcome = render_welcome_email(client, None, "Client Onboarding")
    assert "## Meta Ads\n" in guide
    assert "Facebook Page" not in guide
    assert "Instagram" not in guide
    assert "## Jobber" in guide
    assert "ServiceTitan" not in guide
    assert "ModMed" not in guide
    assert "Google Business Profile" not in guide
    assert "Jobber" in welcome
    assert "the admin email your onboarding contact confirms in writing" in guide
