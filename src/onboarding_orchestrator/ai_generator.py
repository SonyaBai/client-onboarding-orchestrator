"""Welcome email, access guide, and prior-agency release note.

Live mode can call Anthropic Claude or xAI Grok. Demo mode, and any run without
an LLM key, uses the deterministic templates below.
"""

from __future__ import annotations

from dataclasses import dataclass

from onboarding_orchestrator.config import Settings
from onboarding_orchestrator.errors import IntegrationError
from onboarding_orchestrator.integrations.assets import ASSET_SPECS
from onboarding_orchestrator.integrations import http as http_client
from onboarding_orchestrator.models import Client, OnboardingState

_WELCOME_MARK = "<<<WELCOME_EMAIL>>>"
_GUIDE_MARK = "<<<ACCESS_GUIDE>>>"


@dataclass(frozen=True)
class GeneratedPacket:
    welcome_email: str
    access_guide: str
    release_email: str | None
    method: str


class AIGenerator:
    """Build the client-facing onboarding packet."""

    def __init__(self, settings: Settings, dry_run: bool) -> None:
        self.settings = settings
        self.dry_run = dry_run

    def generate(self, client: Client) -> GeneratedPacket:
        release = render_release_email(
            client,
            admin_email=self.settings.onboarding_contact_email,
            team_name=self.settings.onboarding_team_name,
        )
        if self.dry_run:
            return self._from_templates(client, release, method="template")

        provider = self.settings.resolved_ai_provider()
        if provider == "template":
            return self._from_templates(client, release, method="template")
        welcome, guide = self._from_model(provider, client)
        return GeneratedPacket(
            welcome_email=welcome,
            access_guide=guide,
            release_email=release,
            method=provider,
        )

    def _from_templates(self, client: Client, release: str | None, method: str) -> GeneratedPacket:
        return GeneratedPacket(
            welcome_email=render_welcome_email(
                client,
                admin_email=self.settings.onboarding_contact_email,
                team_name=self.settings.onboarding_team_name,
            ),
            access_guide=render_access_guide(
                client,
                admin_email=self.settings.onboarding_contact_email,
                team_name=self.settings.onboarding_team_name,
            ),
            release_email=release,
            method=method,
        )

    def _from_model(self, provider: str, client: Client) -> tuple[str, str]:
        prompt = _user_prompt(client, self.settings.onboarding_contact_email, self.settings.onboarding_team_name)
        if provider == "anthropic":
            text = _anthropic(self.settings, prompt)
        elif provider == "xai":
            text = _xai(self.settings, prompt)
        else:
            raise IntegrationError("ai", f"Unsupported AI provider: {provider}")
        return _split_model_output(text)


def render_followup_nudge(state: OnboardingState, missing_items: list[str], team_name: str) -> tuple[str, str]:
    """Subject and body that list only the open items passed in."""
    subject = f"Still needed to launch {state.business_name}"
    bullets = "\n".join(f"- {label}" for label in missing_items)
    body = (
        f"Subject: {subject}\n\n"
        f"Hi {state.contact_name},\n\n"
        f"Onboarding for {state.business_name} is underway. These items are still open:\n\n"
        f"{bullets}\n\n"
        "Reply with the missing access or files and the checklist will be updated.\n\n"
        "Thank you,\n"
        f"{team_name}\n"
    )
    return subject, body


def render_welcome_email(client: Client, admin_email: str | None, team_name: str) -> str:
    stack = client.tech_stack
    lines = _included_systems(client)
    agency = client.previous_agency
    agency_block = ""
    if agency.has_previous_agency:
        agency_name = agency.agency_name or "the previous marketing partner"
        agency_block = (
            f"A release note for {agency_name} is included with this packet and is ready to send. "
            "It asks for the Meta Business Manager and Ad Account, Facebook Page and Instagram, "
            "Google Business Profile, and the creative files still held from the previous engagement.\n\n"
        )
    admin_line = _admin_sentence(admin_email)
    return (
        f"Subject: Welcome aboard — onboarding for {client.business_name}\n\n"
        f"Hi {client.contact_name},\n\n"
        f"Thank you for signing on. {client.business_name} is now in onboarding for the "
        f"{client.package_name} engagement, and internal setup is underway.\n\n"
        "This note is your welcome packet. The step-by-step access guide that follows matches "
        f"the systems in this package:\n\n"
        f"{lines}\n\n"
        f"{agency_block}"
        "What happens next:\n"
        "1. Work through the access guide and grant the access described there.\n"
        "2. Upload brand files into the folders named in the guide.\n"
        "3. Reply to this email as each section is finished so the checklist can be updated.\n\n"
        f"{admin_line} "
        f"Industry context we have on file: {client.industry}.\n\n"
        "Launch moves as soon as the open access and file items are in. "
        "If a login is held by someone else on your team, forward that section to them and copy this thread.\n\n"
        "Thank you,\n"
        f"{team_name}\n"
    )


def render_access_guide(client: Client, admin_email: str | None, team_name: str) -> str:
    sections = [
        (
            f"# Client access guide for {client.business_name}\n\n"
            f"Prepared for {client.contact_name}. Industry: {client.industry}. "
            f"Package: {client.package_name}.\n\n"
            "Complete the sections below in order. Each section matches a system in this engagement. "
            f"When a step is done, reply to the welcome email so {team_name} can mark it complete."
        )
    ]
    if client.tech_stack.needs_meta_section:
        sections.append(_meta_section(client, admin_email))
    if client.tech_stack.google_business_profile:
        sections.append(_gmb_section(client, admin_email))
    if client.tech_stack.scheduling_tool:
        sections.append(_scheduling_section(client, admin_email))
    sections.append(_asset_section(client))
    if client.previous_agency.has_previous_agency:
        sections.append(_prior_agency_section(client))
    sections.append(
        "## When you are finished\n\n"
        "Reply with the sections you completed. If a step is blocked, name the step and who holds the login. "
        "Items that stay open are checked again on the follow-up cadence, and the reminder names only what is still missing."
    )
    return "\n\n".join(sections).strip() + "\n"


def render_release_email(client: Client, admin_email: str | None, team_name: str) -> str | None:
    agency = client.previous_agency
    if not agency.has_previous_agency:
        return None
    agency_name = agency.agency_name or "your team"
    recipient = agency.contact_name or "team"
    to_line = agency.contact_email or "(add the previous partner's email)"
    grant_target = admin_email or f"the contact {client.contact_name} designates in reply"
    return (
        f"To: {to_line}\n"
        f"Subject: Asset handoff request for {client.business_name}\n\n"
        f"Hello {recipient},\n\n"
        f"{client.contact_name} at {client.business_name} has started a new digital marketing engagement "
        f"and asked {team_name} to coordinate a clean handoff from {agency_name}. "
        "Please treat this note as a formal request to release access and transfer the assets listed below.\n\n"
        f"Please transfer or release the following to {grant_target}:\n\n"
        "1. Meta Business Manager and Ad Account\n"
        "   - Partner access or an ownership transfer of the Ad Account used for paid social.\n"
        "   - Confirmation that billing contacts can be updated by the business.\n"
        "2. Facebook Page and Instagram\n"
        "   - Admin access on the Facebook Page.\n"
        "   - Admin or linked access on the Instagram account.\n"
        "3. Google Business Profile\n"
        "   - Manager or owner access for each location still managed under the previous engagement.\n"
        "4. Creative asset transfer\n"
        "   - Logo files\n"
        "   - Brand Guidelines\n"
        "   - Photos\n"
        "   - Videos\n"
        "   - Other Marketing Materials, including previous ads and working files\n\n"
        "Please reply with a short confirmation as each item is transferred. "
        "If something is unavailable, name the item and the reason so the business can decide how to replace it.\n\n"
        "Thank you for helping make this a clean transition.\n\n"
        f"{client.contact_name}\n"
        f"{client.business_name}\n"
    )


def _included_systems(client: Client) -> str:
    stack = client.tech_stack
    lines: list[str] = []
    if stack.meta_ads:
        lines.append("- Meta Ads, including a payment method and agency partner or admin access")
    if stack.facebook_page:
        lines.append("- Facebook Page admin access")
    if stack.instagram:
        lines.append("- Instagram linking and admin access")
    if stack.google_business_profile:
        lines.append("- Google Business Profile (GMB) manager access")
    if stack.scheduling_label:
        lines.append(f"- {stack.scheduling_label} access so scheduling stays aligned with campaigns")
    lines.append(
        "- Brand asset uploads: Logo files, Brand Guidelines, Photos, Videos, and Other Marketing Materials"
    )
    return "\n".join(lines)


def _admin_sentence(admin_email: str | None) -> str:
    if admin_email:
        return f"Grant access to {admin_email}."
    return "Grant access to the admin email your onboarding contact confirms in writing."


def _meta_heading(client: Client) -> str:
    stack = client.tech_stack
    names: list[str] = []
    if stack.meta_ads:
        names.append("Meta Ads")
    if stack.facebook_page:
        names.append("Facebook Page")
    if stack.instagram:
        names.append("Instagram")
    if len(names) == 1:
        title = names[0]
    elif len(names) == 2:
        title = f"{names[0]} and {names[1]}"
    else:
        title = ", ".join(names[:-1]) + ", and " + names[-1]
    return f"## {title}"


def _meta_section(client: Client, admin_email: str | None) -> str:
    stack = client.tech_stack
    who = _admin_sentence(admin_email)
    parts = [_meta_heading(client), "", who, ""]
    step = 1
    parts.append(
        f"{step}. Sign in to Meta Business Suite or Business Manager at business.facebook.com "
        "with a person who already manages the business."
    )
    step += 1
    if stack.meta_ads:
        parts.append(
            f"{step}. Open Business settings, then Accounts, then Ad accounts. Select the ad account "
            "used for this engagement. Add the agency as a partner, or add the admin as a person, "
            "with permission to manage campaigns. Full control is appropriate when the package includes account administration."
        )
        step += 1
        parts.append(
            f"{step}. Open Billing, then Payment methods. Add a valid payment method, set it as the primary method, "
            "and confirm the ad account is not on a spending hold."
        )
        step += 1
    if stack.facebook_page:
        parts.append(
            f"{step}. Open Business settings, then Accounts, then Pages. Add the same partner or admin on the "
            f"Facebook Page for {client.business_name} with admin access."
        )
        step += 1
    if stack.instagram:
        parts.append(
            f"{step}. Open Instagram accounts in Business settings. Link the professional Instagram account to the "
            "Facebook Page if it is not already linked, then grant the same admin access."
        )
        step += 1
    parts.append(
        f"{step}. Reply when each grant above is in place. Name any asset that sits in a personal profile "
        "rather than the business portfolio so it can be moved before launch."
    )
    return "\n".join(parts)


def _gmb_section(client: Client, admin_email: str | None) -> str:
    who = admin_email or "the admin email your onboarding contact confirms in writing"
    return "\n".join(
        [
            "## Google Business Profile (GMB)",
            "",
            f"This package includes Google Business Profile manager access for {client.business_name}.",
            "",
            "1. Sign in at business.google.com with an account that already owns the profile.",
            f"2. Select the location, or the location group, for {client.business_name}.",
            "3. Open Business Profile settings, then People and access. On older profiles the path is "
            "Managers under the three-dot menu, then Business Profile settings.",
            f"4. Add {who}.",
            "5. Set the role to Manager. Use Owner only when Manager cannot be granted on that profile.",
            "6. Save, then confirm the invitation shows as pending or active and reply with that status.",
        ]
    )


def _scheduling_section(client: Client, admin_email: str | None) -> str:
    tool = client.tech_stack.scheduling_tool
    label = client.tech_stack.scheduling_label or "the scheduling tool"
    if tool == "servicetitan":
        return _servicetitan_section(client, admin_email, label)
    if tool == "modmed":
        return _modmed_section(client, admin_email, label)
    return _custom_scheduling_section(client, admin_email, label)


def _servicetitan_section(client: Client, admin_email: str | None, label: str) -> str:
    who = admin_email or "the admin email your onboarding contact confirms in writing"
    return "\n".join(
        [
            f"## {label}",
            "",
            f"{label} is the scheduling system of record for {client.business_name}. "
            "Campaign work needs visibility into customers, jobs, and campaign sources. "
            "Payroll and unrelated administration can stay restricted.",
            "",
            f"1. Sign in to {label} as an administrator for {client.business_name}.",
            "2. Open Settings, then People.",
            f"3. Add or invite {who}.",
            "4. Assign a role that can view customers, jobs, and marketing or campaign sources. "
            "An admin role is appropriate when a narrower role cannot see campaign sources.",
            "5. If lead delivery uses an integration, open Settings, then Integrations, and approve the connection "
            "from an administrator account.",
            "6. Confirm the invited person can open the schedule and a customer record, then reply that the invite was accepted.",
        ]
    )


def _modmed_section(client: Client, admin_email: str | None, label: str) -> str:
    who = admin_email or "the admin email your onboarding contact confirms in writing"
    return "\n".join(
        [
            f"## {label}",
            "",
            f"{label} is the scheduling system of record for {client.business_name}. "
            "The access needed here is for appointment coordination and campaign scheduling. "
            "Do not grant clinical chart access unless the practice explicitly decides to.",
            "",
            f"1. Sign in to {label} as a practice administrator.",
            "2. Open the user or staff administration area.",
            f"3. Invite {who}.",
            "4. Grant a role that can view scheduling and appointment availability. "
            "Keep clinical chart permissions off unless the practice has approved that access in writing.",
            "5. Confirm the invitation shows as sent, and reply once it has been accepted.",
        ]
    )


def _custom_scheduling_section(client: Client, admin_email: str | None, label: str) -> str:
    who = admin_email or "the admin email your onboarding contact confirms in writing"
    return "\n".join(
        [
            f"## {label}",
            "",
            f"{label} is the scheduling tool on this engagement for {client.business_name}.",
            "",
            f"1. Sign in to {label} as an administrator.",
            "2. Open the users, staff, or integrations area.",
            f"3. Invite {who} with permission to view the schedule and the booking data needed to coordinate campaigns.",
            "4. Leave unrelated administration restricted.",
            "5. Reply once the invitation has been accepted.",
        ]
    )


def _asset_section(client: Client) -> str:
    lines = [
        "## Brand asset uploads",
        "",
        f"Create the folders below for {client.business_name} and upload the files you already have. "
        "If a folder does not apply, add a short note named README.txt inside that folder saying so, "
        "then tell us so the checklist item can be closed.",
        "",
    ]
    for index, spec in enumerate(ASSET_SPECS, start=1):
        accepted = ", ".join(spec.accepted_types)
        lines.append(f"{index}. {spec.name}: {spec.description} Accepted types: {accepted}.")
    lines.append("")
    lines.append("Folder names to use:")
    for spec in ASSET_SPECS:
        lines.append(f"- {spec.name}")
    return "\n".join(lines)


def _prior_agency_section(client: Client) -> str:
    agency = client.previous_agency
    agency_name = agency.agency_name or "the previous marketing partner"
    recipient = agency.contact_email or "the previous partner's contact"
    return "\n".join(
        [
            "## Prior-agency release",
            "",
            f"A ready-to-send release email for {agency_name} is included in this packet. Send it to {recipient}.",
            "The note asks them to transfer:",
            "",
            "- Meta Business Manager and Ad Account",
            "- Facebook Page and Instagram",
            "- Google Business Profile",
            "- Creative assets: Logo files, Brand Guidelines, Photos, Videos, and Other Marketing Materials",
            "",
            "The checklist tracks each transfer until it is confirmed. Reply with anything the previous partner says they cannot release.",
        ]
    )


def _user_prompt(client: Client, admin_email: str | None, team_name: str) -> str:
    facts = client.model_dump(mode="json")
    admin = admin_email or "the admin email the onboarding contact confirms in writing"
    return (
        "Write a welcome email and a step-by-step client access guide for this signed client.\n"
        f"Sign the welcome email as {team_name}. Tell the client to grant access to {admin}.\n"
        "Include Meta Ads, Facebook Page, and Instagram instructions only for the flags that are true.\n"
        "Include a payment method step only when meta_ads is true.\n"
        "Include Google Business Profile (GMB) manager instructions only when google_business_profile is true.\n"
        "Include scheduling instructions only when scheduling_tool is set. "
        "Use ServiceTitan steps when the tool is servicetitan, ModMed steps when the tool is modmed, "
        "and a generic administrator invite when the tool is anything else. "
        "Do not name a scheduling product that is not this client's tool.\n"
        "ModMed instructions must say clinical chart access stays off unless the practice explicitly approves it.\n"
        "Always include brand asset upload instructions for Logo files, Brand Guidelines, Photos, Videos, "
        "and Other Marketing Materials.\n"
        "When has_previous_agency is true, mention the included release note and that it requests "
        "Meta Business Manager and Ad Account, Facebook and Instagram, Google Business Profile, and creative files.\n"
        "When has_previous_agency is false, do not mention a previous agency.\n"
        f"Client record:\n{facts}\n"
    )


_SYSTEM_PROMPT = (
    "You draft onboarding packets for a digital marketing client-services workflow. "
    "Write in clear, polite, concrete language. Use only the business name, contact, industry, "
    "and package in the client record. Do not invent an organization name or sign the packet as a named individual. "
    "Return exactly two sections and no other text, using these markers:\n"
    f"{_WELCOME_MARK}\n"
    "...welcome email including a Subject line...\n"
    f"{_GUIDE_MARK}\n"
    "...markdown access guide...\n"
)


def _anthropic(settings: Settings, user_prompt: str) -> str:
    payload = http_client.send_json(
        method="POST",
        url="https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": settings.anthropic_api_key or "",
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json_body={
            "model": settings.anthropic_model,
            "max_tokens": 6000,
            "temperature": 0.2,
            "system": _SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": user_prompt}],
        },
        timeout=60.0,
        provider="anthropic",
    )
    content = payload.get("content")
    if isinstance(content, list):
        texts = [block.get("text", "") for block in content if isinstance(block, dict) and block.get("type") == "text"]
        joined = "\n".join(part for part in texts if part).strip()
        if joined:
            return joined
    raise IntegrationError("anthropic", "The model response did not include text content.")


def _xai(settings: Settings, user_prompt: str) -> str:
    payload = http_client.send_json(
        method="POST",
        url=f"{settings.xai_base_url}/chat/completions",
        headers={
            "Authorization": f"Bearer {settings.xai_api_key or ''}",
            "Content-Type": "application/json",
        },
        json_body={
            "model": settings.xai_model,
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        },
        timeout=60.0,
        provider="xai",
    )
    choices = payload.get("choices")
    if isinstance(choices, list) and choices:
        message = choices[0].get("message") if isinstance(choices[0], dict) else None
        if isinstance(message, dict) and isinstance(message.get("content"), str) and message["content"].strip():
            return message["content"].strip()
    raise IntegrationError("xai", "The model response did not include message content.")


def _split_model_output(text: str) -> tuple[str, str]:
    if _WELCOME_MARK not in text or _GUIDE_MARK not in text:
        raise IntegrationError(
            "ai",
            "The model response did not include the welcome email and access guide markers.",
        )
    welcome = text.split(_WELCOME_MARK, 1)[1].split(_GUIDE_MARK, 1)[0].strip()
    guide = text.split(_GUIDE_MARK, 1)[1].strip()
    if not welcome or not guide:
        raise IntegrationError("ai", "The model response left the welcome email or access guide empty.")
    return welcome, guide
