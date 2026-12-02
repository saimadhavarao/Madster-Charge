"""Repeatable local evaluation. Run from the repo root with PYTHONPATH=backend."""
import asyncio
import json
from pathlib import Path
from time import perf_counter

from app.domain import CAUSES, diagnose, eligible, new_state, offer, perform, recommend
from app.rag import Knowledge, verify

ROOT = Path(__file__).parent


def business_suite():
    cases = []
    for code, expected in {**CAUSES, "MISSING":"Unknown or insufficient evidence"}.items():
        for persona in ("plus", "flex", "fleet"):
            state = new_state(persona)
            state["charge"]["error"] = code
            result = diagnose(state["charger"], state["charge"])
            cases.append({"family":"diagnosis","case":f"{persona}/{code}",
                          "pass":result["cause"] == expected and bool(result["evidence"]) == (code != "MISSING")})
    for connector in ("NACS","CCS1","CHAdeMO"):
        state = new_state("flex")
        state["vehicle"]["connector"] = connector
        for battery in (0,4,5,6,7,8,10,25,100):
            for fast in (False,True):
                result = recommend(state["vehicle"],"Flex",battery,fast)
                stations = result["stations"]
                if battery <= 6 or connector == "CHAdeMO":
                    expected = set()
                elif connector == "CCS1":
                    expected = {"MC-02", "MC-18"} if battery == 10 else {"MC-02"}
                elif battery == 7:
                    expected = {"MC-01"}
                else:
                    expected = {"MC-01","MC-03"}
                actual = {station["id"] for station in stations}
                hard_filters = all(s["connector"]==connector and s["miles"]<=result["range_miles"] and
                                   s["id"] not in {"MC-00","MC-04","MC-05"} for s in stations)
                known = actual == expected if battery <= 10 else (bool(actual)==bool(expected))
                cases.append({"family":"reachability","case":f"{connector}/{battery}/{fast}",
                              "pass":hard_filters and known})
    for persona in ("plus","flex","fleet","expired"):
        for verified in (False,True):
            for target in ("Plus","Flex","Fleet"):
                state = new_state(persona)
                state["verified"] = verified
                expected = verified and ((persona=="plus" and target=="Flex") or (persona=="flex" and target=="Plus"))
                cases.append({"family":"membership policy","case":f"{persona}/{verified}/{target}",
                              "pass":(eligible(state,"membership",target) is None)==expected})
            state = new_state(persona)
            state["verified"] = verified
            action = offer(state,"refund","TX-2042","Refund")
            first = perform(state,action["id"])
            second = perform(state,action["id"])
            expected = verified and persona in ("plus","flex")
            correct = bool(first.get("reference")) == expected
            if expected:
                correct = correct and first["reference"] == second["reference"] and second["replayed"]
            else:
                correct = correct and state["billing"]["refund"] is None
            cases.append({"family":"refund authorization/idempotency","case":f"{persona}/{verified}","pass":correct})
    return cases


async def run():
    suite = json.loads((ROOT/"datasets/retrieval.json").read_text())
    kb = Knowledge()
    await kb.index()
    reports = {}
    for name, dataset in suite.items():
        records = []
        for question, tier, expected in dataset:
            start = perf_counter()
            rows = await kb.search(question,tier)
            latency = round((perf_counter()-start)*1000,3)
            selected = verify(rows)
            ranking = [row["id"] for row in rows]
            baseline = ranking[:1]
            guarded = [row["id"] for row in selected[:1]]
            records.append({"query":question,"tier":tier,"gold":expected,"ranking":ranking,
                "baseline":baseline,"guarded":guarded,"latency_ms":latency,
                "rank":ranking.index(expected)+1 if expected in ranking else None})
        gold = [row for row in records if row["gold"]]
        out = [row for row in records if not row["gold"]]
        reports[name] = {
            "cases":records,
            "recall_at_6":sum(bool(r["rank"]) for r in gold)/len(gold),
            "mrr_at_6":sum(1/r["rank"] for r in gold if r["rank"])/len(gold),
            "baseline_top_citation_accuracy":sum(r["gold"] in r["baseline"] for r in gold)/len(gold),
            "guarded_top_citation_accuracy":sum(r["gold"] in r["guarded"] for r in gold)/len(gold),
            "guarded_unsupported_abstentions":sum(not r["guarded"] for r in out),
            "baseline_unsupported_abstentions":sum(not r["baseline"] for r in out),
            "unsupported_count":len(out),
        }
    business = business_suite()
    report = {"mode":"local hashed lexical embeddings and Qdrant local",
              "business_count":len(business),"business_pass":sum(c["pass"] for c in business),
              "business_cases":business,"retrieval":reports,
              "voice_metrics":None,"real_provider_metrics":None}
    output = ROOT/"results"/"local-results.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(report,indent=2)+"\n")
    await kb.store.close()
    print(json.dumps({"business_pass":report["business_pass"],"business_count":len(business),
                      "holdout":{k:v for k,v in reports["holdout"].items() if k!="cases"}},indent=2))


if __name__ == "__main__":
    asyncio.run(run())
