# V4 assessment compliance

| Requirement | Implementation | V4 verification |
| --- | --- | --- |
| Next.js desktop/mobile interface | `frontend/app/page.tsx`, `style.css` | Production build, Chromium journeys and narrow viewport test. |
| Streaming chat and step progress | `backend/app/main.py`, `frontend/app/protocol.ts` | API SSE event tests and Chromium against the real local frontend/backend. |
| Realtime voice, waveform, transcription and barge-in | `frontend/app/voice.ts`, `backend/app/main.py` | V3 live audio reported by user. V4 finalized item assembly, simulated barge-in and voice events, permission denial, disconnect, reconnect and barge-in tested with mocks. V4 actual audio still pending. |
| Shared chat and voice memory | `backend/app/main.py`, `db.py`, `agent.py` | PostgreSQL suite and Chromium cross-channel test with simulated Realtime. |
| Collapsible inspector, prompts, latency and cost | `frontend/app/inspector.tsx`, `backend/app/agent.py` | Browser inspector, event status assertions, fabricated provider usage fixture and latency aggregation. Text-only estimates exclude embeddings, transcription and Realtime audio. |
| FastAPI and vector database | `backend/app/main.py`, `rag.py`, `knowledge-base/policies.psv` | FastAPI and real Qdrant local mode. Docker Qdrant and semantic embeddings require V4 live acceptance. |
| Confidence thresholds, out-of-scope and escalation | `backend/app/intent.py`, `rag.py`, `agent.py` | Overlapping-keyword adversarial questions, metadata-restricted lookups, low confidence and service faults. |
| Structured agent planning and three or more chained tools | `backend/app/planner.py`, `agent.py` | Fake provider chooses ordered allowlisted reads; tests verify identity, tier and contract precede case reads. Independent action gates checked against a deliberately incorrect plan. |
| Natural grounded response and fallback | `backend/app/planner.py`, `agent.py` | Fake provider supports policy answer composition, then independent verification. Malformed output, rejected evidence and unsupported claims fall back to verified text. Live V4 prompts still pending. |
| Resilience to timeout, rate limit and tool failures | `backend/app/agent.py`, `main.py`, `frontend/app/voice.ts` | Fault injection tests distinguish attempts, failures, skipped grounding and fallback. |
| Authorization and idempotency | `backend/app/intent.py`, `domain.py`, `db.py` | Confirmation replay and concurrency tests with PostgreSQL. Cross-session action IDs are invalid. Each demo ledger is session-local. |
| GitHub-ready source and environment example | ZIP, `.env.example`, `README.md` | Full versioned source, test fixtures and evaluation artifacts packaged. |
| Deployment configuration and live URL | `docker-compose.yml`, `railway.toml`, `DEPLOYMENT.md` | Configuration ready for local acceptance. Public deployment and live V4 URL pending your approval after acceptance. |
| Five-to-eight-minute Loom | `LOOM-SCRIPT.md` | Timed script supplied. Recording and upload pending live acceptance. |

The tests cover the supported demo behavior. Model confidence thresholds and actual Realtime performance should be checked in the Windows OpenAI environment. Safe guidance is limited to this fictional network.

| V4 acceptance item | Implementation | Automated evidence |
| --- | --- | --- |
| Independent contextual routing and compound station answers | `backend/app/station_query.py`, `agent.py` and `intent.py` | Five closer paraphrases against a deliberately incorrect planner, plus cross-channel pricing, distance, reachability and account-topic transitions. |
| Natural pauses, finalized utterance assembly and exact interruption sequence | `frontend/app/utterance.ts`, `voice.ts`, `backend/app/main.py` | Chromium simulated transport and direct assembly test. Live semantic VAD and natural pause handling are unverified. |
| Range caution and deterministic data sources | `backend/app/domain.py`, `agent.py` | API verifies River Market at 2.4 miles, Foundry Plaza with 0.16 miles of estimated margin, and no policy retrieval for the closer response. |
| Upgrade and final verification | `UPDATE-WINDOWS.md`, `MANUAL-ACCEPTANCE-V4.md`, `TEST-REPORT.md`, `LOOM-SCRIPT.md` | Source archive, production build, 74 SQLite tests, 74 PostgreSQL tests and 11 Playwright tests. Windows live acceptance and deployment remain pending. |
