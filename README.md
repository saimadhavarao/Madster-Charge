# Madster Charge

Madster Charge is a support workspace for a fictional EV charging network. It investigates a failed charging session, shows the diagnostic evidence, and checks whether an authorized recovery actually started charging. It also handles duplicate billing, membership changes, and compatibility- and battery-aware station recommendations.

**Updating V3 to V4?** Follow [Update on Windows](UPDATE-WINDOWS.md) to preserve your existing `.env` and Docker volumes.

## Run on Windows

Open PowerShell at the extracted repository root with Docker Desktop running.

```powershell
Copy-Item .env.example .env
docker compose up --build
Start-Process http://localhost:3000
```

Choose a demo customer, click **New session**, and verify with **7164**. The default `AI_MODE=mock` uses deterministic local rules and hashed lexical vectors, with no paid provider requests. Set `AI_MODE=openai` and `OPENAI_API_KEY` in `.env`, then restart Compose to enable provider-backed routing, response streaming, semantic embeddings and WebRTC voice. Use an OpenAI project with access to the selected models. See [Deployment](DEPLOYMENT.md).

| Demo customer | What to try |
| --- | --- |
| Mira Chen, Plus | Failed charging and reset success, duplicate refund, or Plus-to-Flex cancellation |
| Jules Rivera, Flex | “My charging session failed. I have 8% battery.” Confirm reset, review alternatives |
| Robin Singh, Fleet | Cancel membership, review the denied operation and open a support ticket |
| Sam Reed, expired Plus | Review account restrictions |

![Verified charger recovery and execution inspector](screenshots/recovery.png)

The configured demo uses isolated synthetic ledger snapshots for each session. Same-session refunds are idempotent. The same synthetic scenario can be run in a fresh session.

## How it works

```mermaid
flowchart TD
    Chat["Chat and confirmation cards"] --> SSE["FastAPI turn stream"]
    Mic["WebRTC and voice transcription"] --> SSE
    SSE --> Flow["Shared support state machine"]
    Flow --> DB["PostgreSQL session and action state"]
    Flow --> KB["Qdrant policy clauses"]
    Flow --> Rules["Diagnostics and business rules"]
    SSE --> Speech["WebRTC speech rendering"]
```

- **Orchestration.** A bounded custom state machine routes case-specific requests and emits identity, membership, commercial contract, retrieval, read, proposal and verification events. OpenAI plans turns from recent conversation and verified case facts, including an ordered list of allowlisted reads. Every executable tool pathway is allowlisted and enforced by the server.
- **Recovery.** The engine maps persisted charger/session evidence to eight known diagnosis categories and an unknown state. A charger reset must be explicitly confirmed. A post-action check reads both charger readiness and session start before recording a verified resolution.
- **Recommendations.** A deterministic filter applies native connector, availability, station health and estimated driving range. Available range is nominal range × 0.8 × max(0, battery percentage minus reserve) ÷ 100. Default reserve is five percentage points. The range margin excludes near-limit stations from recommendations. At critical battery the nearest eligible station wins. Beyond the threshold, eligible stations are scored by charging power, simulated distance and the 20 kWh tier-price estimate. These values illustrate ranking decisions in a fictional network.
- **Grounding.** The policy corpus has 36 versioned clauses. Each row is a self-contained section indexed as one chunk with zero overlap. Keyword metadata helps the mock vector provider, and applies to an independent lexical check in both modes. Tier, version, supported policy subject and effective date constrain evidence. A separate relevance check rejects unsupported requested attributes. OpenAI can compose natural answers for supported policy questions. A separate evidence check gates the candidate before delivery. Financial amounts, action outcomes and range warnings remain deterministic. The inspector shows actual excerpts and cosine scores.
- **State and confirmations.** Proposals track their lifecycle and retire on unrelated requests. A session capability token is hashed at rest. SQLAlchemy optimistic revisions prevent stale writes. Each short-lived confirmation binds a specific mutation and target. The confirmation ID is an idempotency key on the atomic session update.
- **Voice.** WebRTC connects the browser to OpenAI via a server-side SDP exchange. VAD triggers transcription and the transcript feeds the same turn API as chat. Scoped, out-of-band rendering speaks the server reply. Barge-in mutes local playback and clears the provider audio buffer. Only completed playback transcripts are committed to the shared history.
- **Observability.** The inspector shows ordered SSE events and saved traces, lookup and retry durations, prompt templates, grounding evidence, model-reported tokens, text inference cost estimates, and outcomes. Values without provider or timing evidence are omitted.
- **Resilience.** Read, retrieval and model connection steps use bounded attempts. Faults are scoped to one demo session. Model stream failures fall back to verified evidence and retrieval failures offer a support handoff.

## API and verification

`POST /sessions` starts a persona case. `GET /sessions/{id}` restores it. Under the session path, `POST /verify`, `/fault`, `/reset`, `/turn`, `/voice` and `/voice-record` handle verification, simulation, SSE turns, WebRTC signaling and playback persistence. Authenticated calls use `X-Demo-Key`.

[Demo scenarios](DEMO.md) · [Verification and limits](TEST-REPORT.md) · [Evaluation](EVALUATION-REPORT.md) · [Traceability](REQUIREMENTS-TRACEABILITY.md) · [Walkthrough](LOOM-SCRIPT.md) · [Interview prep](INTERVIEW-PREP.md)

The checked-in evaluation is local and deterministic. V3 live OpenAI behavior was reported by the user. Follow the update guide to verify V4 with the same local key and browser. See [assessment compliance](ASSESSMENT-COMPLIANCE.md) before submission.

## V4 acceptance

Apply the [Windows upgrade](UPDATE-WINDOWS.md), then use the [10–15 minute checklist](MANUAL-ACCEPTANCE-V4.md) and [timed Loom script](LOOM-SCRIPT.md). V4 separates the station subject and reference from the last workflow. Verified vehicle, account and station records supply calculations directly. The Realtime transport uses semantic VAD and tracks finalized audio items before creating a turn.

See [architecture](ARCHITECTURE.md), [root causes](ROOT-CAUSE-ANALYSIS.md) and [deployment](DEPLOYMENT.md). Public deployment remains pending live acceptance.
