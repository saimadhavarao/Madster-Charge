# Loom walkthrough script

Target length is seven minutes and forty seconds. Use the live deployment in OpenAI mode after verifying mic access and the scenarios in [DEMO.md](DEMO.md). Run the local V3 acceptance before recording. Keep API keys, config dashboards and any personal browser tabs off-screen.

| Time | Show | Narration |
| --- | --- | --- |
| 0:00–0:40 | Support workspace | “Madster is a fictional charging network. When a charge fails, the driver needs to know what happened and whether the proposed fix actually worked. I built a support agent that can investigate and check that outcome.” |
| 0:40–1:50 | Mira, failed charging, inspector | “The account is verified for this demo session. The agent checks membership and contract separately. Here is the policy clause and the session event behind its diagnosis. I’ll approve the reset now. The outcome changes after it checks both charger status and session start.” |
| 1:50–3:00 | Jules, 8% battery, failed reset | “On this charger the same action doesn’t start a session. The alternatives exclude incompatible and busy ports, then apply the estimated driving range. The station cards show distance, compatible plug, power and an estimated cost.” |
| 3:00–4:15 | Live voice with mic canvas and transcripts | “I'll ask for another station, then interrupt and say I prefer fast charging. Watch the waveform, transcript and playback state. The spoken preference goes through the same recommendation workflow.” |
| 4:15–5:00 | Voice on same session, then chat | “I'll switch back to chat and ask a follow-up without repeating my battery percentage. The backend still has that case context.” |
| 5:00–6:00 | Robin and unsupported policy | “The fleet driver's request is restricted. The agent can offer a ticket, but it can’t change the contract from this account. I’ll compare the legitimate per-kWh rate question with a vehicle battery warranty request and show the guardrail.” |
| 6:00–7:00 | Inspector and timeout injection | “The inspector shows the lookup evidence and actual timing. With timeout injection enabled, it tries twice and returns the verified case details.” |
| 7:00–7:40 | Architecture and evaluation | “The provider handles language and audio. The server enforces mutations. I evaluated retrieval separately against held-out policy questions and evaluated the business rules against deterministic cases. These results represent the local setup.” |

Before recording, clear injected faults, set zoom to show the inspector, confirm audio output and close any unrelated tabs. After recording, play the voice and barge-in segment back, check the time and grant the hiring team access to the actual Loom link.

For V4, use the Jules compound comparison and exact “which one is closer?” interruption during the voice segment. In the pricing segment compare the 20 and 35 kWh quotes. In the Inspector, show that station quotes use verified data without an unrelated policy search.
