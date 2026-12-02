"""Bounded, intent-routed support state machine shared by both channels."""
import asyncio
import logging
from decimal import Decimal, ROUND_HALF_UP
import json
import os
import random
import re
from time import perf_counter

from openai import APIConnectionError, APIStatusError, APITimeoutError
from pydantic import ValidationError
from .station_query import station_query
from .intent import answers_policy_question, candidate_policy_ids, energy_quantity, financial_intent, outside_scope, pricing_intent
from .domain import PRICES, STATIONS, acknowledges, classify, diagnose, eligible, offer, perform, recommend
from .planner import COMPOSE_PROMPT, PLAN_PROMPT, VERIFY_PROMPT, Composition, GroundingError, GroundingVerdict, Plan, compact, redact, resolve_answer, schema
from .rag import MODE, MODEL, client, verify

log = logging.getLogger(__name__)

ACCOUNT = {"charging", "billing", "membership", "alternatives"}


def price(usage):
    raw = json.loads(os.getenv("MODEL_PRICES", '{"gpt-4.1-mini":[0.4,1.6]}')).get(MODEL)
    return round((usage.prompt_tokens * raw[0] + usage.completion_tokens * raw[1])/1e6, 8) if raw else None


async def retry(name, fn, emit, timeout=12):
    for attempt in range(1, 3):
        start = perf_counter()
        source = ("provider" if MODE == "openai" else "simulated") if name in {
            "plan_support_turn", "compose_grounded_reply", "verify_grounded_reply"
        } else "vector search" if name == "search_knowledge_base" else "demo data"
        await emit("tool.started", tool=name, attempt=attempt, source=source)
        try:
            value = await asyncio.wait_for(fn(), timeout)
        except (TimeoutError, APIConnectionError, APIStatusError, OSError, RuntimeError, ValueError) as err:
            status = getattr(err, "status_code", None)
            if isinstance(err, (TimeoutError, APITimeoutError)):
                reason = "timeout"
            elif status == 429 or str(err) == "demo rate limit":
                reason = "rate limit"
            elif isinstance(err, GroundingError):
                reason = err.reason
            elif isinstance(err, json.JSONDecodeError):
                reason = "invalid_json"
            elif isinstance(err, ValidationError):
                reason = "invalid_json" if any(v["type"] == "json_invalid" for v in err.errors()) else "schema_validation"
            elif isinstance(err, (APIConnectionError, APIStatusError)):
                reason = "provider_error"
            else:
                reason = "unavailable"
            temporary = reason in {"timeout", "rate limit", "unavailable"} or (
                reason == "provider_error" and (status is None or status in {408, 500, 502, 503, 504})
            )
            log.info("step=%s reason=%s status=%s retry=%s", name, reason, status, attempt < 2 and temporary)
            await emit("tool.failed", tool=name, attempt=attempt, reason=reason, http_status=status,
                       duration_ms=round((perf_counter() - start)*1000, 1))
            if attempt == 2 or not temporary:
                raise
            await emit("tool.retrying", tool=name, attempt=attempt+1, reason=reason)
            await asyncio.sleep(.15 * attempt + random.uniform(0, .05))
        else:
            await emit("tool.completed", tool=name, attempt=attempt,
                       result=value if isinstance(value, (dict, list, bool, str)) else None,
                       duration_ms=round((perf_counter() - start)*1000, 1))
            return value


async def inspect(name, value, emit):
    async def read():
        return value
    return await retry(name, read, emit)


async def report_usage(usage, stage, emit):
    if usage:
        await emit("model.usage", stage=stage, model=MODEL, input=usage.prompt_tokens,
                   output=usage.completion_tokens, estimated_usd=price(usage), source="provider")


async def route(text, state, emit):
    intent = classify(text, state["context"])
    fallback = Plan(workflow=intent, operation="default", station_id=None, reads=[])
    if MODE != "openai" or intent in {"unsupported", "clarify"}:
        return fallback
    packet = {**compact(state), "current_request": redact(text)}

    async def classify_remote():
        if state["fault"] in {"llm_timeout", "rate_limit"}:
            raise TimeoutError() if state["fault"] == "llm_timeout" else RuntimeError("demo rate limit")
        await emit("prompt", stage="plan", template=PLAN_PROMPT, model=MODEL,
                   inputs={"context_fields": list(packet["case"]), "history_count": len(packet["recent_messages"])})
        async with client() as api:
            response = await api.chat.completions.create(model=MODEL, max_completion_tokens=150,
                response_format=schema(Plan), messages=[
                    {"role": "system", "content": PLAN_PROMPT},
                    {"role": "user", "content": json.dumps(packet)},
                ])
        await report_usage(response.usage, "plan", emit)
        return Plan.model_validate_json(response.choices[0].message.content or "")

    try:
        plan = await retry("plan_support_turn", classify_remote, emit, timeout=9)
        # Preserve explicit account/action boundaries and known station references.
        if intent in ACCOUNT | {"clarify"} and plan.workflow != intent:
            return fallback
        if len(plan.reads) > 3 or len(plan.reads) != len(set(plan.reads)):
            await emit("plan.rejected", reason="invalid read list")
            return fallback
        return plan
    except Exception:
        await emit("model.fallback", stage="plan", reason="No validated provider plan; using local routing.")
        return fallback


async def action_events(action, emit, *, latest=False):
    if action:
        history = action["transitions"][-1:] if latest else action["transitions"]
        for entry in history:
            await emit("action.lifecycle", action_id=action["id"], kind=action["kind"], status=entry["status"])


async def advise(state, emit, text="", plan=None):
    facts = state["context"]
    battery = facts.get("battery")
    if battery is None:
        return "What percentage of battery remains at Depot Commons?"
    tier = state["customer"]["tier"] if state["customer"]["status"] == "active" else "Flex"
    result = await inspect("rank_charging_stations", recommend(
        state["vehicle"], tier, battery, facts.get("fast", False),
        float(os.getenv("BATTERY_RESERVE", "5"))), emit)
    previous = (facts.get("station_result") or {}).get("stations", [])
    options = result["stations"]
    facts["station_result"] = result
    await emit("stations", **result)
    lower = text.lower()
    query = station_query(text, facts)
    attrs = set(query.attributes)
    if plan and plan.operation in {"distance", "reachability"}:
        attrs.add("distance" if plan.operation == "distance" else "reach")
    named = next((item for item in STATIONS if item["name"].lower() in lower), None)
    first = query.selector == "first"
    compare = query.compare or bool(plan and plan.operation == "compare")
    fastest = query.selector == "fastest" or bool(plan and plan.operation == "fastest")
    nearest = query.selector == "nearest" or bool(plan and plan.operation == "nearest")
    reach = "reach" in attrs
    by_id = {item["id"]: item for item in options}
    referenced = None
    if named:
        referenced = named["id"]
    elif first and previous:
        referenced = previous[0]["id"]
    elif query.selector == "other":
        others = [item["id"] for item in previous if item["id"] != facts.get("station_reference")]
        if len(others) != 1:
            return "Which other station do you mean?"
        referenced = others[0]
    elif not compare and not fastest and not nearest:
        if query.selector == "focus" and facts.get("station_reference") in by_id:
            referenced = facts["station_reference"]
        elif plan and plan.station_id in by_id:
            referenced = plan.station_id
    if not result["recommended"] and not (referenced and ("how far" in lower or "distance" in lower)):
        return None
    if first and not previous:
        return "Which station do you mean? There isn't a previous list in this session."
    if not referenced and not (nearest or fastest or compare) and re.search(r"\b(?:it|that one)\b", lower) and len(options) > 1:
        return "Which station do you mean?"
    selected = by_id.get(referenced) if referenced else (
        result["fastest"] if fastest or compare else result["nearest"] if nearest else result["recommended"])
    if referenced and not selected:
        if named and ("how far" in lower or "distance" in lower):
            return f'{named["name"]} is {named["miles"]:g} miles away in the simulated network.'
        return "That station is outside the current compatible and available options."
    if not selected and named:
        return f'{named["name"]} is {named["miles"]:g} miles away in the simulated network.'
    pricing = pricing_intent(text, facts) == "station_price" or bool(plan and plan.operation == "station_price")
    if not compare and (not pricing or energy_quantity(text) is not None):
        facts["station_reference"] = selected["id"]
    if nearest and attrs <= {"distance"}:
        return f'{selected["name"]} is closer, at {selected["miles"]:g} miles.' if "closer" in lower else (
            f'{selected["name"]} is the nearest compatible option, at {selected["miles"]:g} miles.')
    if compare and len(options) >= 2 and (not attrs or attrs & {"distance", "cost"}):
        pair = [by_id[s["id"]] for s in previous if s["id"] in by_id][:2] or options[:2]
        if len(pair) < 2:
            pair = options[:2]
        quantity = Decimal(energy_quantity(text) or "20")
        if not 0 < quantity <= 500:
            return "Enter an energy amount greater than 0 and at most 500 kWh."
        parts = []
        for station in pair:
            amount = (quantity * Decimal(str(station["rate"]))).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
            parts.append(f'{station["name"]}: {station["miles"]:g} miles, {station["kw"]} kW, ${amount:.2f} for {quantity:g} kWh.')
        marginal = next((station for station in pair if station["marginal"]), None)
        if marginal:
            parts.append(f'With {battery:g}% battery, avoid {marginal["name"]} if possible. It leaves only {marginal["headroom"]:g} miles of estimated range margin. {result["recommended"]["name"]} is the recommended simulated option.')
        if reach or marginal:
            parts.append("Simulated estimates cannot guarantee reachability.")
        return " ".join(parts)
    if pricing:
        caution = ""
        if selected["marginal"]:
            caution = (f' At {battery:g}% battery, avoid this marginal option if possible. '
                       f'It leaves only {selected["headroom"]:g} miles of estimated range margin. '
                       f'{result["recommended"]["name"]} is the recommended simulated alternative.')
        quantity = energy_quantity(text)
        if quantity is None and re.search(r"\bper\s+kwh\b|\brate\b", lower):
            return f'The simulated energy rate at {selected["name"]} is ${selected["rate"]:.2f} per kWh.' + caution
        if quantity is None and "speed" in attrs:
            return f'{selected["name"]} provides {selected["kw"]} kW at ${selected["rate"]:.2f} per kWh.' + caution
        if quantity is None:
            return "How many kWh would you like to charge?"
        units = Decimal(quantity)
        if not 0 < units <= 500:
            return "Enter an energy amount greater than 0 and at most 500 kWh."
        total = (units * Decimal(str(selected["rate"]))).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)
        reply = f'Charging {units.normalize():f} kWh at {selected["name"]} would cost an estimated ${total:.2f} at ${selected["rate"]:.2f} per kWh.'
        if "speed" in attrs:
            reply += f' Its charging power is {selected["kw"]} kW.'
        if "distance" in attrs:
            reply += f' It is {selected["miles"]:g} miles away.'
        reply += caution
        if re.search(r"fees?|tax", lower):
            reply += " This is the energy charge only."
        return reply
    if not fastest and not compare and attrs <= {"distance"} and (referenced or (plan and plan.operation == "distance")) and not reach and (
        "how far" in lower or "far away" in lower or "distance" in lower or (plan and plan.operation == "distance")
    ):
        return f'{selected["name"]} is {selected["miles"]:g} miles away.'
    safety = (f'At {battery:g}% battery, the estimated driving budget is {result["range_miles"]:g} miles. '
              'Simulated estimates cannot guarantee reachability.')
    if selected["marginal"]:
        safe = result["recommended"]
        safety = (f'At {battery:g}% battery, I recommend avoiding this marginal option if possible. It leaves only {selected["headroom"]:g} miles within the estimated '
                  f'{result["range_miles"]:g}-mile budget. {safe["name"]} is the recommended option '
                  f'at {safe["miles"]:g} miles. Simulated estimates cannot guarantee reachability.')
    if compare and len(options) >= 2:
        valid_previous = [by_id[item["id"]] for item in previous if item["id"] in by_id]
        pair = valid_previous[:2] if len(valid_previous) >= 2 else options[:2]
        ordered = sorted(pair, key=lambda x: -x["kw"])
        high, low = ordered
        facts["station_reference"] = high["id"]
        return f'{high["name"]} is faster at {high["kw"]} kW versus {low["name"]} at {low["kw"]} kW. ' + safety
    if fastest or nearest or reach or referenced:
        qualifier = "the fastest listed option" if fastest else "the nearest compatible option" if nearest else "an available compatible option"
        return (f'{selected["name"]} is {qualifier}: {selected["miles"]:g} miles away at '
                f'{selected["kw"]} kW. ' + safety)
    return (f'{selected["name"]} is the recommended simulated option: {selected["miles"]:g} mi away, '
            f'{selected["connector"]}, {selected["kw"]} kW and about ${selected["cost_20kwh"]:.2f} for 20 kWh. '
            + safety)


async def escalation(state, reason, emit):
    state["outcome"] = "support offered"
    await emit("workflow.escalation_offered", reason=reason)
    if not state["verified"]:
        return reason + " Verify your demo account to open a support ticket."
    action = offer(state, "ticket", reason, "Create simulated support ticket")
    await action_events(action, emit)
    await emit("confirmation.required", action=action)
    return reason + " You can confirm a simulated support ticket below."


async def workflow(state, command, kb, emit, checkpoint, retired):
    text = command.message.strip()
    if command.action_id:
        replay = command.action_id in state["actions"]
        pending = state["pending"]
        name = pending["kind"] if pending and pending["id"] == command.action_id else "confirmation"
        start = perf_counter()
        previous = len(pending.get("transitions", [])) if pending else 0
        await emit("tool.started", tool=name, attempt=1, input={"confirmation_id": command.action_id})
        result = perform(state, command.action_id)
        await checkpoint()
        action = state.get("action_history", {}).get(command.action_id)
        if action and not replay:
            for entry in action["transitions"][previous:]:
                await emit("action.lifecycle", action_id=action["id"], kind=name, status=entry["status"])
        await emit("tool.failed" if "error" in result or result.get("recovery_verified") is False else "tool.completed",
                   tool=name, attempt=1, result=result, duration_ms=round((perf_counter()-start)*1000,1))
        if not state["pending"]:
            state["outcome"] = None
        if "error" in result:
            return result["error"], []
        if replay:
            detail = " Reference " + result["reference"] + "." if result.get("reference") else ""
            return "This action was already processed." + detail, []
        if result["kind"] == "reset":
            charger = await inspect("get_charger_status", state["charger"], emit)
            session = await inspect("verify_charging_recovery", state["charge"], emit)
            success = charger["status"] == "ready" and session["started"]
            state["outcome"] = "resolved" if success else "recovery unsuccessful"
            if success:
                return "The simulated charger is ready and session CH-4821 has started. Recovery is verified.", []
            alternative = await advise(state, emit)
            if alternative:
                return "The reset did not start the charging session. " + alternative, []
            return await escalation(state, "The reset failed and no simulated station meets the extra range margin. Consider human support or roadside assistance.", emit), []
        state["outcome"] = "escalated" if result["kind"] == "ticket" else "resolved"
        if result["kind"] == "refund":
            return f'Simulated refund of ${result["amount"]:.2f} recorded. Reference {result["reference"]}.', []
        if result["kind"] == "membership":
            return f'The simulated account now shows {result["tier"]} membership.', []
        return f'Simulated support ticket {result["reference"]} created.', []

    if state["pending"] and acknowledges(text):
        return "Use the confirmation card to approve this specific action.", []
    await action_events(retired, emit, latest=True)
    state["outcome"] = None
    if retired and retired["status"] == "cancelled":
        return "The pending action was cancelled.", []
    if outside_scope(text):
        await emit("retrieval.skipped", reason="outside support domain")
        return "Madster supports its charging network. Contact your vehicle manufacturer for vehicle warranties or repairs, or your insurer for coverage questions.", []
    plan = await route(text, state, emit)
    intent = plan.workflow
    await emit("intent.classified", workflow=intent)
    state["context"]["intent"] = intent
    battery = re.search(r"(?<![\w.])([+-]?\d+(?:\.\d+)?)\s*(?:%|percent\b)", text, re.I)
    if battery:
        value = float(battery[1])
        if not 0 <= value <= 100:
            return "Battery percentage must be between 0 and 100.", []
        state["context"]["battery"] = value
    if re.search("fast", text, re.I):
        state["context"]["fast"] = True
    if re.search("closest|nearest", text, re.I):
        state["context"]["fast"] = False
    if intent in ACCOUNT:
        verified = await inspect("verify_identity", state["verified"], emit)
        if not verified:
            return "Verify the synthetic account in the reviewer panel to access its case data.", []
        customer = await inspect("get_membership", {k: state["customer"][k] for k in ("tier", "status")}, emit)
        await inspect("get_contract", {"role": state["customer"]["role"], "active": customer["status"] == "active",
                                      "commercial": customer["tier"] == "Fleet"}, emit)

    if intent == "clarify":
        return "What would you like help with: a charging session, a station, billing, or your membership?", []
    if intent in {"unsupported", "escalation"}:
        return await escalation(state, "This request needs review by human support.", emit), []
    financial = financial_intent(text)
    if intent == "billing" and financial not in {"duplicate_report", "refund_request", "refund_policy", "payment_history", "payment_dispute", "decline"}:
        return "Are you looking for your payment history, disputing a charge, or requesting a refund?", []
    rate = intent == "membership" and pricing_intent(text, state["context"]) == "rate"
    if rate and not re.search(r"benefits|reactivat|renew", text, re.I):
        active = state["customer"]["status"] == "active"
        tier = state["customer"]["tier"] if active else "Flex"
        amount = PRICES[tier]
        await inspect("get_simulated_energy_rate", {"tier": tier, "usd_per_kwh": amount}, emit)
        if not active:
            return f"Your Plus discount is expired. The simulated Flex rate is ${amount:.2f} per kWh.", []
        return f"Your current simulated {tier} charging rate is ${amount:.2f} per kWh.", []
    if intent == "billing" and financial == "decline":
        return "No refund was requested or issued on this turn.", []
    if intent == "billing" and financial in {"payment_history", "payment_dispute"}:
        bill = await inspect("get_billing_history", state["billing"], emit)
        answer = f'The demo billing record shows ${bill["amount"]:.2f} for transaction {bill["id"]}.'
        if financial == "payment_dispute":
            answer += (f' It is marked as a duplicate of {bill["original"]}.' if bill["duplicate"]
                       else ' The record does not identify a duplicate or explain the charge further.')
        if bill["refund"]:
            answer += f' The recorded simulated refund reference is {bill["refund"]}.'
        return answer, []
    if intent == "alternatives":
        await inspect("get_registered_vehicle", state["vehicle"], emit)
        await emit("retrieval.skipped", reason="verified vehicle, simulated station catalog and tier rates")
        for tool in plan.reads:
            if tool != "get_registered_vehicle":
                await emit("plan.read_skipped", tool=tool, reason="read outside selected workflow")
        result = await advise(state, emit, text, plan)
        return (result or await escalation(state, "No compatible, available simulated station meets the extra range margin. Consider human support or roadside assistance.", emit)), []
    expired = intent == "membership" and state["customer"]["status"] != "active"
    key = {"billing": "billing refund duplicate charged twice", "membership": "membership change downgrade upgrade cancel fleet contract",
           "charging": "charging reset session " + str(state["charge"]["error"]),
           "alternatives": "alternative compatible station battery range fast charging"}.get(intent, text)
    benefits = intent == "membership" and (bool(re.search(r"benefit|discount|rate", text, re.I)) or plan.operation == "benefits" or pricing_intent(text, state["context"]) == "rate")
    if expired:
        key = "expired plus benefits discounted rates reactivate renewal lapsed inactive"
    elif benefits:
        key = f'{state["customer"]["tier"]} service tier priority standard dedicated support benefits energy price'
    policy_ids = candidate_policy_ids(text) if intent == "policy" else None
    if policy_ids == set():
        await emit("retrieval.skipped", reason="no supported policy subject")
        return await escalation(state, "I couldn't verify enough policy evidence to answer this request.", emit), []
    async def retrieve():
        if state["fault"] == "retrieval_failure":
            raise RuntimeError("Demo retrieval failure")
        return await kb.search(redact(key), state["customer"]["tier"] if state["verified"] else None, policy_ids)
    try:
        rows = await retry("search_knowledge_base", retrieve, emit)
    except Exception:
        await emit("retrieval.failed", reason="policy search unavailable")
        await emit("grounding.skipped", reason="no retrieval results")
        return await escalation(state, "I couldn't verify enough policy evidence to answer this request.", emit), []
    citations = [] if state["fault"] == "low_confidence" else verify(rows)
    if benefits and not expired:
        policy_id = {"Flex": "SV-01", "Plus": "SV-02", "Fleet": "SV-03"}[state["customer"]["tier"]]
        citations = [row for row in citations if row["id"] == policy_id]
    if expired:
        citations = [row for row in citations if row["id"] in {"ME-07", "ME-04"}]
        citations.sort(key=lambda row: row["id"] != "ME-07")
    await emit("retrieval.completed", hits=rows, metadata_policy_ids=sorted(policy_ids) if policy_ids else None, threshold=float(os.getenv(
        "RAG_THRESHOLD", ".25" if MODE == "openai" else ".15")))
    if intent == "policy":
        citations = [] if state["fault"] == "low_confidence" else verify(
            [row for row in rows if answers_policy_question(text, row)])
    await emit("grounding.verified" if citations else "grounding.rejected", passed=bool(citations),
               citations=[r["id"] for r in citations], reason=None if citations else "insufficient relevant evidence")
    if not citations:
        return await escalation(state, "I couldn't verify enough policy evidence to answer this request.", emit), []
    if intent == "policy":
        return "Madster policy says: " + citations[0]["clause"], citations
    if intent == "billing" and financial == "refund_policy":
        policy = {"Flex": "BL-01", "Plus": "BL-02", "Fleet": "BL-03"}[state["customer"]["tier"]]
        matching = [row for row in citations if row["id"] == policy]
        if not matching:
            return "I couldn't verify the refund policy for your membership.", []
        return matching[0]["clause"], matching
    planned_reads = {}
    readers = {
        "get_registered_vehicle": ({"charging", "alternatives"}, "vehicle"),
        "get_charging_session": ({"charging"}, "charge"),
        "get_charger_status": ({"charging"}, "charger"),
        "get_billing_history": ({"billing"}, "billing"),
    }

    async def read_once(name):
        if name not in planned_reads:
            planned_reads[name] = await inspect(name, state[readers[name][1]], emit)
        return planned_reads[name]

    for name in plan.reads:
        if intent in readers[name][0]:
            await read_once(name)
        else:
            await emit("plan.read_skipped", tool=name, reason="read outside selected workflow")
    kind = None
    target = None
    if intent == "charging":
        await read_once("get_registered_vehicle")
        await read_once("get_charging_session")
        await read_once("get_charger_status")
        diagnosis = await inspect("diagnose_charging_failure", diagnose(state["charger"], state["charge"]), emit)
        state["diagnosis"] = diagnosis
        await emit("diagnosis", **diagnosis)
        if state["charge"]["started"]:
            state["outcome"] = "resolved"
            return "The simulated charging session is already running.", citations
        if "reset" not in diagnosis["actions"]:
            return await escalation(state, diagnosis["cause"] + ". A reset is unavailable for this case.", emit), citations
        if not re.search(r"\b(?:reset|failed|failure|stall|stuck|fault|won.t|cannot|can.t|isn.t|not)\b", text, re.I):
            return f'{diagnosis["cause"]}. Would you like to discuss a simulated charger reset?', citations
        kind, target = "reset", state["charger"]["id"]
        attempted = any(action.get("kind") == kind for action in state["actions"].values())
        if attempted and not re.search(r"\b(?:retry|try (?:the )?reset again|reset (?:it|the charger) again)\b", text, re.I):
            state["outcome"] = "recovery unsuccessful"
            return "The previous reset did not start charging. I can check other stations or review an explicit reset retry.", citations
        label = f"Reset simulated charger {target}"
        body = diagnosis["cause"] + ". " + " ".join(diagnosis["evidence"]) + "."
    if intent == "billing":
        if financial not in {"refund_request", "duplicate_report"}:
            return "Which payment do you want to discuss?", []
        bill = await read_once("get_billing_history")
        kind, target = "refund", bill["id"]
        label = f'Refund ${bill["amount"]:.2f} on {target}'
        body = f'Transaction {target} is marked as a duplicate of {bill["original"]}.' if bill["duplicate"] else "The transaction has no duplicate capture."
    if intent == "membership":
        if expired:
            answer = "Your Plus membership is expired. Plus benefits and discounted charging rates ended with the contract."
            if re.search(r"reactivat|renew", text, re.I) or plan.operation == "reactivation":
                answer = "I can't reactivate an expired membership directly. Human support can review renewal options."
                answer = await escalation(state, answer, emit)
            return answer, citations
        if benefits:
            tier = state["customer"]["tier"]
            benefit = {"Plus": "priority support", "Flex": "standard support", "Fleet": "dedicated fleet support"}[tier]
            return f'Your {tier} membership includes {benefit}. The demo rate is ${PRICES[tier]:.2f} per kWh.', citations
        kind = "membership"
        match = re.search(r"\b(?:to|want)\s+(plus|flex)\b", text, re.I)
        target = match[1].title() if match else "Flex" if re.search("cancel|downgrade", text, re.I) else "Plus" if "upgrade" in text.lower() else None
        if not target:
            return citations[0]["clause"] + " Which change would you like to review?", citations
        label = f"Switch to {target}"
        body = citations[0]["clause"]
    denial = await inspect("check_action_eligibility", eligible(state, kind, target) or "", emit)
    if denial:
        if intent == "membership" or intent == "charging":
            return await escalation(state, denial, emit), citations
        return denial, citations
    existing = state["pending"]
    if existing and (existing["kind"], existing["target"]) == (kind, target):
        action = existing
    else:
        action = offer(state, kind, target, label)
    await action_events(action, emit)
    state["outcome"] = "awaiting customer confirmation"
    await emit("confirmation.required", action=action)
    return body + " Review the proposed action and use the confirmation card if you'd like to proceed.", citations


async def stream_reply(body, citations, state, command, emit):
    injected = state["fault"] in {"llm_timeout", "rate_limit"}
    if MODE != "openai" and not injected:
        yield body
        return
    intent = state["context"].get("intent")
    # Keep verified prices, safety statements and mutation outcomes verbatim.
    # Use independently audited natural language on informational policy answers.
    if not injected and (command.action_id or state["outcome"] or not citations or
                         intent != "policy"):
        await emit("model.skipped", stage="reply", reason="direct verified answer")
        yield body
        return
    packet = {"question": redact(command.message), "channel": command.channel,
              "verified_answer": body, "evidence": [{k: r[k] for k in ("id", "clause")} for r in citations]}
    await emit("prompt", stage="reply", template=COMPOSE_PROMPT, model=MODEL,
               inputs={"channel": command.channel, "policy_ids": [r["id"] for r in citations]})

    async def compose():
        if state["fault"] == "llm_timeout":
            raise TimeoutError()
        if state["fault"] == "rate_limit":
            raise RuntimeError("demo rate limit")
        started = perf_counter()
        raw = []
        async with client() as api:
            stream = await api.chat.completions.create(model=MODEL, stream=True,
                stream_options={"include_usage": True}, max_completion_tokens=220,
                response_format=schema(Composition), messages=[
                    {"role": "system", "content": COMPOSE_PROMPT},
                    {"role": "user", "content": json.dumps(packet)},
                ])
            async with stream:
                async for chunk in stream:
                    await report_usage(chunk.usage, "reply", emit)
                    delta = chunk.choices[0].delta.content if chunk.choices else None
                    if delta:
                        if not raw:
                            await emit("model.first_token", elapsed_ms_from_model=round((perf_counter()-started)*1000,1))
                        raw.append(delta)
        composition = Composition.model_validate_json("".join(raw))
        return resolve_answer(body, citations, composition, command.channel)

    async def verify_reply(answer):
        await emit("prompt", stage="verification", template=VERIFY_PROMPT, model=MODEL,
                   inputs={"policy_ids": [r["id"] for r in citations]})
        async with client() as api:
            result = await api.chat.completions.create(model=MODEL, max_completion_tokens=36,
                response_format=schema(GroundingVerdict), messages=[
                    {"role": "system", "content": VERIFY_PROMPT},
                    {"role": "user", "content": json.dumps({**packet, "candidate": answer})},
                ])
        await report_usage(result.usage, "verification", emit)
        return GroundingVerdict.model_validate_json(result.choices[0].message.content or "").supported

    try:
        answer = await retry("compose_grounded_reply", compose, emit, timeout=10)
        supported = await retry("verify_grounded_reply", lambda: verify_reply(answer), emit, timeout=7)
        await emit("response.grounding_accepted" if supported else "response.grounding_rejected")
        if supported:
            yield answer
            return
    except Exception as err:
        await emit("response.grounding_rejected", reason="validation or provider failure",
                   category=type(err).__name__)
    await emit("model.fallback", stage="reply", reason="using independently verified source text")
    yield body
