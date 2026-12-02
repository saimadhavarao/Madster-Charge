# Acceptance and requirements traceability

For Phase 2 verification and updated statuses, see [Assessment compliance](ASSESSMENT-COMPLIANCE.md). Historical v1 test references below describe the original assessment run.

PASS requires a test or an observed check. BLOCKED identifies an unavailable prerequisite. NOT VERIFIED identifies a path with implementation but without sufficient proof. FAIL identifies an incomplete capability.

| Acceptance criterion | Status | Evidence |
| --- | --- | --- |
| Frontend starts | PASS | Next.js production server and Chromium journeys |
| Backend starts | PASS | Uvicorn health readiness and automated API requests |
| PostgreSQL migrations | PASS | Alembic upgrade and 24 tests using a PostgreSQL 19.0 pre-release server with UTF-8; Docker's PostgreSQL 16 image was not run |
| Synthetic seed loads | PASS | Four persona cases and 35 stations in API and deterministic evaluation |
| Qdrant indexes and retrieves | PASS | Local Qdrant client runs the actual collection/filter/query API; separate Qdrant HTTP service unverified |
| Real AI text streams | BLOCKED | OpenAI integration in `agent.py`; no authorized key |
| Real agent events reach UI | PASS | Chromium inspector shows tool events from FastAPI SSE |
| Identity, membership, contract tool chain | PASS | `test_recovery_and_order` |
| Tier-specific retrieval | PASS | Retrieval evaluation holdout includes Flex, Plus and fleet fixtures |
| Grounded answers include citations | PASS | Case workflows emit citations and grounding events; holdout first citation accuracy 18/21 |
| Low-confidence requests clarify or escalate | PASS | Unsupported policy browser scenario and API grounding tests |
| Simulated mutations persist | PASS | PostgreSQL tests and reopened refund browser session |
| Sensitive actions require explicit confirmation | PASS | API bare-yes, stale confirmation and authorization tests |
| Duplicate refunds prevented | PASS | API replay and concurrent requests |
| Charging diagnoses supported by evidence | PASS | Nine end states covered by domain tests |
| Alternative options enforce connector and reachability | PASS | Domain hard-filter tests and station browser journey |
| Post-action verification distinguishes successful and failed recovery | PASS | Both reset browser scenarios and API assertions |
| Live microphone and assistant audio | BLOCKED | Real WebRTC call requires OpenAI credentials and a microphone |
| Actual waveform | NOT VERIFIED | Web Audio analyser implementation; browser mock uses a silent stream |
| Live voice transcripts | BLOCKED | Event integration and mocked rendering tested; live provider transcripts unverified |
| Voice interruption | BLOCKED | Mock browser exercises barge-in state and server recording; real playback interruption unverified |
| Shared persistent session state | PASS | Voice-marked API turns and mock WebRTC browser flow share facts |
| Timeout and rate-limit recovery | PASS | Both simulated faults retry twice and fall back |
| Tool failure recovery | PASS | Retrieval failure tests and unsuccessful charger reset |
| Observability drawer | PASS | Inspector browser check, measured step timing and trace events |
| Cost estimate | PASS | Deterministic pricing calculation and missing-price handling tested; live usage remains unverified |
| Responsive frontend | PASS | Chromium viewport check at 360 px plus desktop journeys |
| Automated tests | PASS | See TEST-REPORT.md |
| Frontend production build | PASS | Next.js build and TypeScript check |
| Evaluation artifacts | PASS | Local script produced row-level observations for 113 business checks and 24 held-out retrieval questions |
| Documentation matches implementation | PASS | Run instructions, demo scripts and limitations checked against code |
| Deployment configuration | NOT VERIFIED | Compose and Railway/Vercel configuration present; Docker Compose and hosting unavailable here |
| Live demo URL | BLOCKED | Requires account deployment and provider verification |
| Repository secret scan | PASS | Archive structure and patterns checked; no runtime credentials shipped |
| Source archive | PASS | ZIP entry integrity and extraction verified before delivery |

## Scope gaps

| Brief item | Status | Current implementation |
| --- | --- | --- |
| Approximate historical data volumes | FAIL | Four complete synthetic personas with one active case each and 35 stations with 105 ports. Bulk customer, vehicle, billing and historical session datasets are absent. |
| Role-specific fleet accounts | FAIL | Fleet driver restrictions implemented. Fleet administrator self-service workflow is absent. |
| Secondary grounding and retrieval filters | PASS | Keyword and score check, tier/version filter, effective date check, and deterministic business outcomes. |
| Connector metadata filtering | FAIL | Vehicle compatibility filtering happens in the station engine. A connector metadata filter for policy retrieval is absent. |
| Provider reasoning and generation | NOT VERIFIED | Structured intent fallback, streaming transition sentence, provider embeddings and realtime speech payloads. Factual conclusions are generated by deterministic rules and retrieved clauses. |
| Full voice cost and latency evaluation | BLOCKED | Audio usage may be available in live response events. Mock and real audio pricing and end-to-end interruption metrics have not been evaluated. |
| Complete replay and automatic SSE resumption | FAIL | Stored trace replay and session restoration available. An interrupted stream cannot resume by event ID. |
| Full baseline comparison | FAIL | Implemented comparison covers retrieval and abstention. Autonomous resolution and live metrics were not benchmarked against a baseline. |
| Loom upload | BLOCKED | Walkthrough script and checklist provided. The author will record and upload. |
