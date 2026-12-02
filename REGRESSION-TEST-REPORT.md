# Phase 2 regression test report
For V3 results, see [TEST-REPORT.md](TEST-REPORT.md). The results below are the historical V2 run.

| Check | Result |
| --- | --- |
| Backend with SQLite and Qdrant local mode | 37 passed, 0 failed, 0 skipped |
| Backend with PostgreSQL 19.0 pre-release and Qdrant local mode | 37 passed, 0 failed, 0 skipped |
| Playwright with Chromium against the local production frontend | 9 passed, 0 failed, 0 skipped |
| Next.js production build and TypeScript check | Passed |
| Reproducible local evaluation | 113/113 business cases, 21/21 recall at six and 18/21 first citations on answerable holdout queries |

| Regression | Coverage |
| --- | --- |
| Station distance, comparisons, nearest/fastest preference, named and pronoun references, context across a failed reset | `test_contextual_recommendations_and_reset_lifecycle`, fake-provider planning test, Chromium cross-channel test |
| Low battery prioritization and marginal options | Hard-filter, failed-reset, station-margin and no-eligible-station tests |
| Unintended reset repeats, stale pending actions, pre-plan concurrency, cancellation | Lifecycle, obsolete confirmation race, cancellation and historical-evidence browser tests |
| Active and expired benefits, reactivation and fleet authorization | Membership status, reactivation and fleet denial tests |
| Refund replay and concurrent mutation | Bare-yes, refund replay and parallel confirmation tests |
| Chat-to-voice and voice-to-chat, duplicate and fragmented transcript, interruption | Chromium fake WebRTC test plus backend interrupted playback record test |
| Retrieval confidence, unavailable retrieval and prompt injection | Threshold, unsupported, simulated fault and guard tests |
| Inspector timing and provider cost | API attempt event tests, strict-schema fake-provider usage, and frontend aggregation test |
| Session isolation and identity | Contract isolation, unverified account and bad-PIN tests |

The earlier browser run used a missing Chromium executable. Once Chromium was provisioned, a browser regression exposed the missing “fast charging” classification label. Both were fixed before the final run. Pytest emits one TestClient dependency deprecation warning.

The fake provider exercises the structured plan and composition contracts without a live call. The mock Realtime harness exercises provider-event handling and visual state without proving audio or transcription quality. The user reported successful live OpenAI text and audio on v1. V2 live provider behavior and the Windows Docker upgrade require verification using [UPDATE-WINDOWS.md](UPDATE-WINDOWS.md). No v2 deployment was created.
