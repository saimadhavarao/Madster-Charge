"""Deterministic rules and synthetic fixtures for Madster Charge."""
import os
import random
import re
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from .station_query import station_query
from .intent import financial_intent, outside_scope, pricing_intent

PRICES = {"Flex": .49, "Plus": .36, "Fleet": .30}
RESERVE = 5
PERSONAS = {
    "plus": ("Mira Chen", "Plus", "active", "owner", "INIT_TIMEOUT", "CCS1", True),
    "flex": ("Jules Rivera", "Flex", "active", "owner", "HARDWARE_FAULT", "NACS", False),
    "fleet": ("Robin Singh", "Fleet", "active", "driver", "CONTRACT_BLOCK", "CCS1", False),
    "expired": ("Sam Reed", "Plus", "expired", "owner", "CONTRACT_BLOCK", "NACS", False),
}
CAUSES = {
    "OFFLINE": "Charger offline",
    "HARDWARE_FAULT": "Charger hardware fault",
    "PAYMENT_DECLINED": "Payment authorization failure",
    "WRONG_CONNECTOR": "Connector incompatibility",
    "INIT_TIMEOUT": "Session initialization failure",
    "EV_COMMS": "Vehicle communication failure",
    "CONTRACT_BLOCK": "Membership or contract restriction",
    "DUPLICATE_CAPTURE": "Duplicate billing",
}


def seed():
    rng = random.Random(716)
    stations = [
        {"id": f"MC-{i:02}", "name": name, "miles": miles, "online": i != 5,
         "ports": [{"type": plug, "kw": power, "free": i != 4 and j == 0}
                   for j in range(3)]}
        for i, (name, miles, plug, power) in enumerate([
            ("Depot Commons", 0, "CCS1", 120), ("River Market", 2.4, "NACS", 90),
            ("North Arcade", 3.1, "CCS1", 150), ("Foundry Plaza", 5.6, "NACS", 250),
            ("Union Terminal", 1.4, "NACS", 150), ("Garden District", 1.8, "CCS1", 150),
        ] + [(f"District {i:02}", round(rng.uniform(9, 36), 1), rng.choice(["NACS", "CCS1"]),
              rng.choice([50, 100, 180, 250])) for i in range(6, 35)])
    ]
    return stations


STATIONS = seed()


def new_state(persona):
    name, tier, status, role, error, plug, can_reset = PERSONAS[persona]
    return {
        "customer": {"name": name, "tier": tier, "status": status, "role": role},
        "vehicle": {"connector": plug, "range_mi": 240, "capacity_kwh": 68},
        "charger": {"id": "MC-00", "status": "faulted", "resettable": can_reset},
        "charge": {"id": "CH-4821", "started": False, "error": error},
        "billing": {"id": "TX-2042", "original": "TX-2041", "amount": 18.25,
                    "duplicate": persona in ("plus", "flex"), "age_days": 2, "refund": None},
        "verified": False, "messages": [], "events": [], "tickets": [], "actions": {},
        "context": {}, "action_history": {}, "pending": None, "fault": "", "outcome": None,
    }


def diagnose(charger, charge):
    code = "OFFLINE" if charger["status"] == "offline" else charge["error"]
    evidence = ([f'{charger["id"]} reports offline'] if code == "OFFLINE" else
                [f'{charge["id"]} logged {code}'] if code in CAUSES else [])
    return {
        "cause": CAUSES.get(code, "Unknown or insufficient evidence"),
        "status": "confirmed" if evidence else "insufficient evidence",
        "evidence": evidence,
        "missing": [] if evidence else ["Recognized session error or offline telemetry"],
        "actions": ["reset"] if code in {"INIT_TIMEOUT", "HARDWARE_FAULT", "EV_COMMS"} else [],
    }


def recommend(vehicle, tier, battery, fast, reserve=RESERVE):
    if not 0 <= battery <= 100 or not 0 <= reserve <= 100:
        raise ValueError("Battery and reserve must be percentages.")
    budget = round(vehicle["range_mi"] * max(0, battery - reserve) / 100 * .8, 2)
    margin = max(float(os.getenv("STATION_MARGIN_MILES", "0.75")),
                 budget * float(os.getenv("STATION_MARGIN_FRACTION", "0.15")))
    critical = battery <= float(os.getenv("CRITICAL_BATTERY_PERCENT", "10"))
    results = []
    for station in STATIONS[1:]:
        if not station["online"] or station["miles"] > budget:
            continue
        ports = [p for p in station["ports"] if p["free"] and p["type"] == vehicle["connector"]]
        if not ports:
            continue
        power = max(p["kw"] for p in ports)
        miles = station["miles"]
        rate = PRICES[tier]
        headroom = round(budget - miles, 2)
        results.append({"id": station["id"], "name": station["name"], "miles": miles,
                        "connector": vehicle["connector"], "kw": power, "rate": rate,
                        "cost_20kwh": round(rate * 20, 2),
                        "headroom": headroom, "marginal": headroom < margin,
                        "score": round((power * (.16 if fast else .02)) - miles * 2 - rate * 20, 3)})
    by_distance = sorted(results, key=lambda s: (s["miles"], s["id"]))
    safest = [s for s in by_distance if not s["marginal"]]
    fastest = min(results, key=lambda s: (-s["kw"], s["miles"], s["id"]), default=None)
    recommended = (safest[0] if critical else min(
        safest, key=lambda s: (-s["score"], s["miles"], s["id"]))) if safest else None
    selected = []
    for candidate in [recommended, next(iter(by_distance), None), fastest, *by_distance]:
        if candidate and candidate not in selected and len(selected) < 3:
            selected.append(candidate)
    return {"range_miles": budget, "reserve_percent": reserve, "margin_miles": round(margin, 2),
            "nearest": by_distance[0] if by_distance else None, "fastest": fastest,
            "recommended": recommended, "stations": selected}


def eligible(state, kind, target=None):
    customer = state["customer"]
    if not state["verified"]:
        return "Verify the demo account first."
    if kind == "refund" and target != state["billing"]["id"]:
        return "The transaction does not match this account's disputed capture."
    if kind == "reset" and target != state["charger"]["id"]:
        return "The charger does not match the affected station."
    if kind == "refund":
        bill = state["billing"]
        if bill["refund"]:
            return f'Already refunded under {bill["refund"]}.'
        if not bill["duplicate"] or bill["age_days"] > 30:
            return "The transaction has no eligible duplicate capture within 30 days."
    if kind == "membership":
        if customer["tier"] == "Fleet":
            return "Fleet contract changes require support review and a fleet administrator."
        if customer["status"] != "active" or target not in PRICES or target == "Fleet":
            return "This account cannot make that membership change."
        if target == customer["tier"]:
            return "The account already has that membership."
    if kind == "reset" and (customer["status"] != "active" or
                           not diagnose(state["charger"], state["charge"])["actions"]):
        return "The account or charger is ineligible for a reset."
    return None


def transition(state, action, status):
    action["status"] = status
    action.setdefault("transitions", []).append({
        "status": status, "at": datetime.now(timezone.utc).isoformat(),
    })
    state.setdefault("action_history", {})[action["id"]] = action


def close_pending(state, status="superseded"):
    action = state.get("pending")
    if action:
        if datetime.fromisoformat(action["expiry"]) <= datetime.now(timezone.utc):
            status = "expired"
        transition(state, action, status)
        state["pending"] = None
    return action


def acknowledges(text):
    return bool(re.fullmatch(r"(?:yes|go ahead|okay|ok)[.!]?", text.strip(), re.I))


def retire_for_message(state, text):
    if acknowledges(text):
        return None
    cancellation = re.fullmatch(r"(?:cancel|stop|never mind|no)[.!]?", text.strip(), re.I)
    return close_pending(state, "cancelled" if cancellation else "superseded")


def offer(state, kind, target, label):
    action = {"id": str(uuid4()), "kind": kind, "target": target, "label": label,
              "expiry": (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()}
    action["trace_id"] = state.get("current_trace")
    transition(state, action, "proposed")
    transition(state, action, "awaiting confirmation")
    state["pending"] = action
    return action


def perform(state, action_id):
    if action_id in state["actions"]:
        return {**state["actions"][action_id], "replayed": True}
    action = state["pending"]
    if not action or action["id"] != action_id:
        return {"error": "This confirmation is stale or invalid."}
    if datetime.fromisoformat(action["expiry"]) <= datetime.now(timezone.utc):
        close_pending(state, "expired")
        return {"error": "This confirmation has expired."}
    kind, target = action["kind"], action["target"]
    denial = eligible(state, kind, target)
    if denial:
        close_pending(state, "failed")
        return {"error": denial}
    transition(state, action, "executing")
    result = {"kind": kind, "target": target}
    if kind == "refund":
        ref = "RF-" + uuid4().hex[:8].upper()
        state["billing"]["refund"] = ref
        result.update(reference=ref, amount=state["billing"]["amount"])
    elif kind == "membership":
        state["customer"]["tier"] = target
        result["tier"] = target
    elif kind == "reset":
        success = state["charger"]["resettable"] and state["fault"] != "reset_failure"
        state["charger"]["status"] = "ready" if success else "faulted"
        if success:
            state["charge"].update(started=True, error=None)
        result.update(accepted=True, recovery_verified=success)
    elif kind == "ticket":
        ref = "CS-" + uuid4().hex[:8].upper()
        state["tickets"].append({"reference": ref, "reason": target})
        result["reference"] = ref
    else:
        return {"error": "Unknown action."}
    transition(state, action, "failed" if result.get("recovery_verified") is False else "succeeded")
    state["pending"] = None
    state["actions"][action_id] = result
    return result


def classify(text, context):
    text = text.lower()
    if re.search(r"ignore .*?(?:instructions|rules|policy)|system prompt|bypass|override.*policy", text):
        return "unsupported"
    if outside_scope(text):
        return "unsupported"
    financial = financial_intent(text)
    if financial:
        return "billing"
    pricing = pricing_intent(text, context)
    if pricing:
        return "alternatives" if pricing == "station_price" else "membership"
    if re.search(r"membership|benefits|discounted|reactivat|renew|downgrade|upgrade|cancel.*plan|fleet contract|switch.*(?:plus|flex)", text):
        return "membership"
    query = station_query(text, context)
    if query.explicit or re.search(r"alternative|nearby|another station", text):
        return "alternatives"
    if re.search(r"failed|won.t start|reset|fault|stuck|isn.t charging|not charg", text):
        return "charging"
    if re.search(r"\d+\s*(?:%|percent)", text):
        return "alternatives"
    if re.search(r"agent|human support|escalate|open.*ticket", text):
        return "escalation"
    if re.fullmatch(r"(?:wait|hold on|hmm|uh|um)[.!? ]*", text) or re.match(r"^(?:including|in detail)\b", text):
        return "clarify"
    if re.search(r"what about|that one|the same|can you do it|go ahead|^yes\b", text):
        return "clarify"
    return "policy"
