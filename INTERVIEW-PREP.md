# Interview prep

**Why EV charging?** A useful support response has to account for telemetry, eligibility and whether a fix worked. A charger-reset acknowledgement is a concrete example of why tool success and customer success are different.

**Why a custom state machine?** The brief allowed one. Each intent has a bounded set of reads, a rule check and an optional confirmed mutation. It avoids another orchestration runtime while preserving explicit transitions. The model routes ambiguous language. The backend owns tool selection after routing and the permitted actions.

**How do chat and voice share state?** Browser transcription feeds the same SSE endpoint with a voice channel marker. The session aggregate stores case facts and verification. The voice client persists played transcripts separately after playback. Barge-in mutes locally, cancels or clears the realtime response, and discards the unplayed assistant transcript.

**How do you prevent duplicate refunds?** The pending confirmation ID is checked against the requested action. An optimistic SQL update commits the reference and replay ledger together. The same ID returns the original reference and a new request checks the billing record for an existing refund.

**Why Qdrant and clause-sized chunks?** Qdrant has filters suitable for tier and version lookup. Each source row is already one complete clause, so overlap would duplicate evidence. A score threshold and keyword cross-check gate retrieval. Cosine similarity is a ranking signal.

**What do the retrieval results show?** The local held-out set did well at returning the expected clause in the top six. Three valid queries got the wrong first citation. The secondary filter abstained on the three unsupported questions, but the small set gives limited evidence about novel questions.

**How are charging options ranked?** Filter for a free matching native port and operational status first. Compute a battery-adjusted budget, discount it and reserve five percentage points by default. Rank the surviving set by distance, power and a tier-based estimate. Cost is constant across these fictional same-tier stations, so power and distance determine the ordering.

**What does resilience look like?** Provider and retrieval setup calls have timeouts and bounded retries. Confirmed writes rely on an atomic SQL revision update. If a response is lost, the browser restores persisted state. The inspector records observed durations and model-reported token counts. The text cost estimate multiplies prompt and output counts by configured prices per million.

**What would change in production?** Integrate identity and vendor telemetry, use a durable action and audit ledger, add account-level and provider-side controls, verify freshness and vehicle compatibility, and measure retrieval, outcomes, latency and interruption behavior on representative traffic.
