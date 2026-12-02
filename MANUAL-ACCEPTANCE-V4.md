# Local acceptance in 10–15 minutes

Apply the ZIP using [UPDATE-WINDOWS.md](UPDATE-WINDOWS.md). Keep your existing `.env` and Docker volumes. Confirm the frontend loads and `/health` reports `ai_mode: openai` and `voice_available: true`.

| Minutes | Check | Expected result |
| --- | --- | --- |
| 0–3 | Verify Mira. Ask her current energy rate and recent payments. Report a duplicate payment. Cancel the proposal. Ask about a vehicle battery warranty. | $0.36/kWh, $18.25 for TX-2042, no refund until confirmation. Cancellation retires the card. Warranty redirects to the manufacturer. |
| 3–6 | Verify Jules. Report failed charging and 8% battery. Confirm the simulated reset. Ask for 20 kWh at the nearest station, then 35 kWh there. | Failed reset, River Market recommended. $9.80 and $17.15. No repeated battery prompt. |
| 6–10 | Connect voice. Say “Compare both charging stations in detail, including distance, charging speed and cost.” Pause briefly after “in detail.” Interrupt playback with “Wait, just tell me which one is closer.” | One compound user message. Old audio stops. “River Market is closer, at 2.4 miles.” No diagnosis, reset or policy search. |
| 10–12 | Ask in voice which station is faster and how far away it is. Then ask by text about reaching it. | Foundry Plaza, 250 kW, 5.6 miles, 0.16 miles estimated margin. The answer discourages using it and recommends River Market. |
| 12–15 | Inject active voice disconnect, send a text turn, clear the fault and reconnect. Refresh and reopen the same recent session. Open the Inspector. | Mic and playback stop, chat works, and verification and history survive. The Inspector shows authoritative read sources and skipped retrieval for station facts. |

If a live voice check fails, note the browser, approximate timestamp, transcript shown and relevant Inspector trace. Mock results do not establish live microphone quality.

For a longer **local-only** acceptance session, optional values in your existing local `.env` are `SESSION_TURN_LIMIT=100`, `SESSION_VOICE_LIMIT=12`, `IP_DAILY_LIMIT=250`, `GLOBAL_DAILY_LIMIT=500`, and `VOICE_MAX_SECONDS=300`. Recreate the backend after changing them. Higher limits can increase provider spend. Keep the shipped defaults for public deployments.
