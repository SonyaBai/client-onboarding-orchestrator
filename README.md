# Client Onboarding Orchestrator

Automation for the multi-tool setup that follows a signed client contract in a digital marketing client-services workflow. One run opens the CRM record, the client channel, the project board, and the brand-asset manifest, then drafts the welcome packet for that client's stack.

## 1. Identify a Problem

A signed contract still leaves a launch waiting on a chain of manual setup:

- A contact and an onboarding pipeline record have to be created in the CRM.
- A client channel has to be created, the right people invited, and a checklist posted and pinned.
- A project board has to be filled with the tasks that match the package: paid social access, Google Business Profile when it is included, a scheduling tool when it is included, brand files, and a prior-agency handoff when one is still in the way.
- The client needs a welcome email and a step-by-step access guide that matches their stack, covering Meta Ads, the Facebook Page, Instagram, a payment method, and the folders for Logo files, Brand Guidelines, Photos, Videos, and Other Marketing Materials.
- When a previous marketing partner still holds the ad account, the social profiles, the Google Business Profile, or the creative files, someone has to write a release request and then remember to track it.
- Items that sit unfinished for two days stall the launch unless someone notices and sends a follow-up that names only what is still missing.

Doing that by hand produces uneven checklists, slow handoffs, and launches that wait on access nobody has asked for twice.

## 2. The Agent

```mermaid
flowchart TD
  signed[Contract signed]
  signed --> cli[CLI onboard]
  signed --> hook["POST /webhooks/contract-signed"]
  cli --> orch[Onboarding orchestrator]
  hook --> orch
  orch --> ghl[GoHighLevel contact and pipeline]
  orch --> assets[Brand asset manifest]
  orch --> packet[Welcome email and access guide]
  orch --> gate{Previous agency on file}
  gate -->|Yes| release[Release email and handoff tasks]
  gate -->|No| board[Notion onboarding page]
  release --> board
  board --> slack[Slack channel, invites, and pinned checklist]
  slack --> state[Checklist state file]
  state --> scan[Follow-up check]
  scan --> nudge[Nudge naming open items past the threshold]
```

### Workflow stages

1. **Trigger.** A signed contract starts the run from `onboard --client client.json` or from `POST /webhooks/contract-signed`.
2. **GoHighLevel.** Upsert the contact and create the onboarding pipeline record.
3. **Brand assets.** Write a folder manifest for Logo files, Brand Guidelines, Photos, Videos, and Other Marketing Materials.
4. **Client packet.** Draft a welcome email and a step-by-step access guide for the systems in the package.
5. **Prior-agency handoff.** When `previous_agency.has_previous_agency` is true, draft a ready-to-send release email and add handoff tasks to the Notion page and the Slack checklist. The release asks for the Meta Business Manager and Ad Account, Facebook Page and Instagram, Google Business Profile, and the creative files.
6. **Notion.** Create an onboarding page of stack-specific tasks under the configured parent page.
7. **Slack.** Create `#client-<slug>`, invite configured team members and guests, post the checklist, and pin it.
8. **State.** Save the checklist under `data/state/` so a later check can see what is still open.

Google Business Profile steps appear in the access guide when the package includes GMB. ServiceTitan steps appear for home-services scheduling. ModMed steps appear for a medical practice, and those steps keep clinical chart access out of the request unless the practice approves it. Any other scheduling tool gets a short administrator-invite section under its own name.

### Integrations

| Step | Module | Live call |
| --- | --- | --- |
| Contact and pipeline | `integrations/ghl.py` | LeadConnector contacts upsert and opportunities |
| Client channel | `integrations/slack.py` | `conversations.create`, member and guest invites, `chat.postMessage`, `pins.add` |
| Project board | `integrations/notion.py` | `POST /v1/pages` with to-do blocks |
| Brand files | `integrations/assets.py` | Local folder manifest |
| Welcome packet | `ai_generator.py` | Anthropic Claude, xAI Grok, or the built-in templates |

### Demo mode and live mode

**Demo mode** (`--mode demo`) is the default when the live integration keys are empty. It runs the full workflow with the fictional sample clients, fills the packet from the built-in templates, and writes a structured dry-run log of every provider payload to `output/<client-id>/dry_run_log.json`. Tokens in those logs are redacted. No external API is called.

**Live mode** (`--mode live`) sends those payloads to GoHighLevel, Slack, and Notion using credentials from `.env`. The packet uses Anthropic when `ANTHROPIC_API_KEY` is set, xAI Grok when only `XAI_API_KEY` is set, and the same templates when neither key is set. `AI_PROVIDER` can force `anthropic`, `xai`, or `template`.

Copy `.env.example` to `.env` and replace the placeholders before a live run. `.env` is gitignored. A live run without the required keys stops with the missing variable names and does not call the providers.

### 48-hour follow-up loop

`check-followups` and `POST /followups/check` read `data/state/`. An item is due when it is still incomplete and it has been open for at least the threshold. The default threshold is 48 hours (`FOLLOWUP_THRESHOLD_HOURS`). The draft names only those due items. Completed items stay off the note, and incomplete items that are newer than the threshold stay off the note too.

`--threshold-hours 0` is a useful demo: every item is due immediately, so you can read the nudge right after onboarding. A normal check run just after onboarding reports that nothing is due yet.

Mark an item from the API with `POST /onboarding/{client_id}/checklist/{item_id}` and `{"completed": true}`, or from the CLI:

```bash
python -m onboarding_orchestrator mark-complete --client-id <client-id> --item-id meta_payment_method
```

Running onboarding again for the same contact keeps existing completion status and the original open time, so a re-run does not reset the 48-hour clock.

### Quickstart

Requires Python 3.11 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

Demo mode, with the fictional HVAC client (Meta Ads, Google Business Profile, ServiceTitan, previous agency) and the fictional dermatology client (Meta Ads, Facebook, Instagram, ModMed, no previous agency):

```bash
onboard --client examples/sample_servicetitan_client.json --mode demo
onboard --client examples/sample_modmed_client.json --mode demo
check-followups --threshold-hours 0 --mode demo
```

Each demo run writes the welcome email, access guide, asset manifest, and dry-run log under `output/`. The ServiceTitan sample also writes `agency_release_email.md`. Checklist state is written under `data/state/`. Both directories are gitignored.

Start the API and post the same payload:

```bash
python -m onboarding_orchestrator serve
curl -X POST http://127.0.0.1:8000/webhooks/contract-signed \
  -H 'Content-Type: application/json' \
  --data-binary @examples/sample_modmed_client.json
curl -X POST http://127.0.0.1:8000/followups/check \
  -H 'Content-Type: application/json' \
  -d '{"threshold_hours": 0}'
```

Live mode:

```bash
cp .env.example .env
# Replace the placeholder keys, location, pipeline, Slack ids, and Notion parent page.
onboard --client examples/sample_servicetitan_client.json --mode live
python -m onboarding_orchestrator serve --mode live
```

When `WEBHOOK_SECRET` is set, send it as the `X-Webhook-Secret` header.

| Variable | Role |
| --- | --- |
| `GHL_API_KEY`, `GHL_LOCATION_ID`, `GHL_PIPELINE_ID` | Required for a live CRM write. `GHL_PIPELINE_STAGE_ID` is optional; otherwise the first stage on the pipeline is used. |
| `SLACK_BOT_TOKEN` | Required to create the channel, invite, post, and pin. |
| `SLACK_TEAM_MEMBER_IDS`, `SLACK_GUEST_EMAILS` | Optional comma-separated invite lists. |
| `NOTION_API_KEY`, `NOTION_PARENT_PAGE_ID` | Required to create the onboarding page. |
| `ANTHROPIC_API_KEY` or `XAI_API_KEY` | Optional. Empty keys use the template packet. |
| `ONBOARDING_CONTACT_EMAIL` | Optional address the guide tells the client to invite. |
| `FOLLOWUP_THRESHOLD_HOURS` | Default 48. |

### Layout

```text
src/onboarding_orchestrator/
  models.py  config.py  ai_generator.py  orchestrator.py  api.py  cli.py
  integrations/ghl.py  integrations/slack.py  integrations/notion.py  integrations/assets.py
examples/sample_servicetitan_client.json
examples/sample_modmed_client.json
tests/
```

## 3. The Result

The figures below are illustrative agency benchmarks for planning. They describe the operational outcome this workflow is built to produce.

| Outcome | Manual coordination (illustrative) | With this orchestrator (illustrative) |
| --- | --- | --- |
| Time spent provisioning each client | 3 to 4 hours across CRM, chat, and docs | One run, usually under 15 minutes of operator time |
| Checklist consistency | Whichever tasks the person running onboarding remembers | The same conditional checklist for every signed client |
| Time to launch | Launch waits while access and files sit in inboxes | Open items are visible on the channel, the board, and the state file the day the contract is signed |
| Prior-agency handoff | A custom email written from scratch, then tracked in someone's notes | A ready-to-send release note plus handoff tasks on the board and the pinned checklist |
| Follow-up | Someone has to remember who still owes access | A 48-hour check drafts a nudge that names only the items still open |

Demo mode is how you inspect that behavior before any credential is configured. Live mode is the same workflow pointed at the real accounts in `.env`.
