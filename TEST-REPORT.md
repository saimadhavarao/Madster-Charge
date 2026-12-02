# V4 verification

| Executed check | Result |
| --- | --- |
| Backend API and unit tests, SQLite + Qdrant local | 74 passed |
| Backend API and unit tests, PostgreSQL 19 pre-release + Qdrant local | 74 passed |
| Playwright Chromium against the local production frontend and API | 11 passed |
| Next.js production build and TypeScript | Passed |
| Local deterministic evaluation | 113/113 business rules. Top-six recall 21/21 and first-citation accuracy 18/21 for answerable questions. |

The backend regression suite includes a provider that deliberately routes the closer question to charging. The local station route still answers directly without invoking policy retrieval, charger diagnosis or confirmation. It also covers the full comparison, 20-to-35 kWh follow-up, contextual distance and reachability, benefits plus price, authorization, idempotency, isolation, concurrent confirmations and provider fallback.

The Chromium test uses simulated WebRTC events and a silent Web Audio stream. It sends partials, reorders finals, duplicates item IDs, interrupts the first response, sends the exact follow-up, confirms its expected reply, and checks active disconnect, reconnect, transport loss, permission denial and session-limit cleanup. Transcript assembly also has a direct unit test. These checks establish event handling, not microphone or speaker behavior.

Structured plans and composition are tested using OpenAI response fixtures. No OpenAI credentials were available for this V4 run. Live semantic VAD, real transcription and acoustic echo suppression, real audio playback, OpenAI embeddings and the Windows Docker Compose upgrade still need acceptance verification. The PostgreSQL test uses an actual PostgreSQL server outside Compose. One TestClient dependency deprecation warning remains.

The first regression run exposed that a quantity-only follow-up could still bypass pricing because it lacked a price keyword. The fix treats an explicit energy quantity and a contextual charging reference as a price inquiry.
