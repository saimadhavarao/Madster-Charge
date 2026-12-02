# Reviewer scenarios

After upgrading, run the short [V3 acceptance sequence](UPDATE-WINDOWS.md#live-v3-acceptance-with-your-existing-key). See [LOOM-SCRIPT.md](LOOM-SCRIPT.md) for the timed recording.

Choose the profile, start a new session and verify with code `7164`. Keep **Inspector** open when demonstrating a tool chain.

| Scenario | Steps | Expected evidence |
| --- | --- | --- |
| Reset succeeds | Mira → Failed charging → Confirm action | Identity, membership, contract and policy events. Charger ready and CH-4821 started. |
| Reset fails | Jules → “My charging session failed. I have 8% battery.” → Confirm action | Reset acknowledged, session still stopped, River Market recommended. Foundry Plaza is faster but marginal at 8%. |
| Duplicate billing | Mira → Duplicate billing → Confirm action → Ask for the refund again | An RF reference is stored on TX-2042. The same transaction cannot be refunded again. |
| Contract restriction | Robin → Manage membership | Fleet administrator restriction remains enforced. A support ticket can be confirmed separately. |
| Unsupported question | Ask about monarch butterfly migration | Insufficient evidence and a ticket offer. No ticket exists until the offer is confirmed. |
| Voice barge-in | In OpenAI mode, connect the microphone and ask for a station with 8% battery. While the reply plays, say “I prefer fast charging.” | Playback should stop, the inspector should show an interruption and the next turn should reuse the battery percentage. Verify on your browser. |
| Shared memory | Begin a refund discussion in chat. In voice ask “What about that one?” then return to chat. | Billing context persists. Confirming requires the specific onscreen action. |
| Fault handling | Reviewer controls → Model timeout or Provider rate limit → ask about charging | Two failed attempts followed by a deterministic evidence response. Retrieval offline should instead offer escalation. |

| V3 rate and in-domain boundary | Mira → ask current rate → ask about EV battery warranty | $0.36/kWh without a refund card, then manufacturer redirection without a battery range citation. |
| V3 contextual station quote | Jules → find alternatives at 8% in voice → ask 20 kWh at the nearest station in chat | River Market costs an estimated $9.80. |
| V3 active disconnect | While connected, select Voice disconnection, send a chat turn, clear the fault and reconnect | Mic and playback stop. Text and verified session facts persist. |
