# Changelog

## v3

- Added independent financial intent gates and direct energy pricing.
- Added policy subject and attribute relevance, grounded policy composition, and distinct diagnostic reasons.
- Added model-selected allowlisted reads and context-aware station energy quotes.
- Added active Realtime hangup, immediate local audio teardown, and clearer trace outcomes.
- Added adversarial tests, a Windows backup-and-overlay upgrade, and live acceptance checks.

## v2

- Replaced the transition-only model prompt with a structured planner. It uses recent conversation, verified account and vehicle facts, prior station results, and action history.
- Added constrained answer composition. The provider selects returned evidence and can choose the primary clause for a general policy answer. The server renders approved text and keeps the deterministic answer if validation or a provider request fails.
- Added station reference resolution, nearest and fastest comparisons, and separate marginal and recommended labels. Critical-battery recommendations prefer distance among candidates that clear the uncertainty margin.
- Persisted proposed, awaiting confirmation, executing and terminal action transitions. Unrelated requests supersede the active proposal. Simulated ticket creation is reported only after confirmation.
- Added an expired Plus policy and status-aware benefit and renewal handling.
- Kept the existing WebRTC transport. Tuned capture and VAD, buffered adjacent finalized fragments, deduplicated by provider item ID, and correlated speech events to the originating turn.
- Grouped inspector events by trace and tool attempt. Separated measured tool duration, overall latency, provider first token, usage, estimated text cost, and connection events.
- Associated charger and station evidence with its originating turn. Historical evidence is available in the conversation.
