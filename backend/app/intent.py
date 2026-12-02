"""Independent request gates for financial proposals and policy relevance."""
import re


def outside_scope(text):
    return bool(re.search(
        r"\bwarrant(?:y|ies)\b|\binsurance\b|\b(?:collision|accident) claim\b|"
        r"\b(?:replace|repair|replacement|repairing)\b.{0,35}\b(?:battery|vehicle|car|motor|tire)\b|"
        r"\b(?:battery|vehicle|car|motor|tire)\b.{0,22}\b(?:repair|replacement|replaced)\b", text, re.I))


def financial_intent(text):
    text = text.lower().replace("’", "'")
    if re.search(r"refund|money back", text):
        if re.search(r"\b(?:do not|don't|doesn't|didn't|never|not|no|without|decline|cancel|against)\b[^.!?]{0,50}\b(?:refund|money back)\b", text):
            return "decline"
        if re.search(r"\b(?:policy|rules|terms|eligib(?:le|ility)|how do|how can i|what is|what's|when|would|could i)\b", text):
            return "refund_policy"
        if re.search(r"\b(?:please|can you|could you|i (?:want|need|request)|give me|issue|request|process)\b[^.!?]{0,45}\b(?:refund|money back)\b|^refund\s+(?:me|my|the|this)\b", text):
            return "refund_request"
    if re.search(r"charged twice|charg(?:ed|e) me twice|double[ -](?:charg|bill)|duplicate (?:payment|charge|capture|transaction)|two (?:payments|charges).*one", text):
        if not re.search(r"\b(?:not|never|didn't|if|policy|how|what happens)\b", text):
            return "duplicate_report"
        return "refund_policy"
    if re.search(r"recent (?:payments|transactions|charges)|payment history|billing history|show.*(?:payments|transactions)|list.*(?:payments|transactions)", text):
        return "payment_history"
    if re.search(r"why.*\b(?:charged|charge|payment)\b|explain.*\b(?:charge|payment|amount)\b|disput|unexpected charge", text):
        return "payment_dispute"
    if re.search(r"refund|money back|\bbilling\b|(?:help with|check|look at) (?:my |a |the )?(?:payment|charge)", text):
        return "billing_clarify"
    return None


def energy_quantity(text):
    match = re.search(r"(?<![\w.])([+-]?\d+(?:\.\d{1,3})?)(?:\s*)(?:kwh|kilowatt[ -]hours?)\b", text, re.I)
    return match[1] if match else None


def pricing_intent(text, context):
    t = text.lower()
    implicit = (context.get("station_result") and energy_quantity(t) is not None
                and re.search(r"\b(?:charge|there|instead)\b", t))
    if not implicit and not re.search(r"\b(?:price|pricing|rate|rates|cost|paying|how much|quote|estimate)\b", t):
        return None
    if re.search(r"\b(?:parking|tax(?:es)?|idle|booking)\s+(?:fee|fees|charge|charges)\b", t):
        return None
    known = (context.get("station_result") or {}).get("stations", [])
    if any(station["name"].lower() in t for station in known) or re.search(
        r"nearest|closest|fastest|faster|station|charger|first option|foundry plaza|river market", t
    ):
        return "station_price"
    if context.get("station_result") and re.search(r"\b(?:it|there|that one|first one)\b", t):
        return "station_price"
    if energy_quantity(t) is not None or re.search(r"electricity|charging|energy|\bkwh\b|membership|per unit", t):
        return "rate"
    return None


# Narrow policy subjects for the small, curated demo corpus. Related EV words alone
# cannot qualify a passage. Each approved combination maps to an explicit clause.
POLICY_SUBJECTS = (
    (r"offline|outage", {"CH-03"}),
    (r"connector|adapter|ccs1|nacs|plug", {"CH-05", "SV-13", "SV-09"}),
    (r"authorization hold|pending (?:payment|charge|card)|declin", {"CH-06"}),
    (r"availability|available ports?|full station|free ports?|busy station", {"SV-12", "CH-07"}),
    (r"damaged|exposed wires", {"SV-09"}),
    (r"remaining .*range|reachab|battery reserve|derat|stranded", {"SV-05", "CH-08", "CH-07"}),
    (r"coverage|regions|locations", {"SV-04"}),
    (r"confirmation|approve", {"ME-06"}),
    (r"verification|verify.*account|identity", {"ME-05"}),
    (r"reset|initialization|handshake|session start", {"CH-01", "CH-02", "CH-04", "CH-09", "SV-08"}),
    (r"refund|money back|duplicate", {"BL-01", "BL-02", "BL-03", "BL-04"}),
    (r"tax|idle fees?|parking fees?", {"SV-06"}),
)


def candidate_policy_ids(text):
    if outside_scope(text) or re.search(
        r"\b(?:opening hours|hours of operation|reserved parking|free charging for life|"
        r"maximum voltage|battery capacity|insurance|manufacturer|legal liability|phone number|"
        r"accept apple pay|accept paypal|credit score|roaming partners?)\b", text, re.I
    ):
        return set()
    return set().union(*(ids for pattern, ids in POLICY_SUBJECTS if re.search(pattern,text,re.I)))


def answers_policy_question(query, row):
    # For a policy lookup, reject a supported topic paired with an unsupported
    # requested attribute. Structured account/calculation workflows bypass this filter.
    t = query.lower()
    irrelevant = {
        "CH-03": r"\b(?:rebate|discount|compensation|price|insurance|voltage|same.day|how long)\b",
        "CH-05": r"\b(?:rebate|discount|shipping|certification|buy|purchase|buyback|voltage)\b",
        "SV-12": r"\b(?:reserve a port|booking fee|subscription fee|penalty|compensation)\b",
        "CH-08": r"\b(?:calibration|replacement|manufacturer|repair)\b",
        "SV-06": r"\b(?:how much|what is the|rate for)\b.*\b(?:tax|idle fee|parking fee)",
    }
    return row["id"] in candidate_policy_ids(query) and not re.search(irrelevant.get(row["id"], r"(?!)"), t)
