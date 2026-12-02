# Local evaluation

Run from the repository root in a Python environment with `backend/requirements.txt` installed.

```powershell
$env:PYTHONPATH = "backend"
$env:AI_MODE = "mock"
python evaluation/run.py
```

| Measurement | Result |
| --- | --- |
| Deterministic business-rule cases | 113/113 |
| Retrieval holdout | 24 questions, of which 21 have an expected citation |
| Recall@6 | 21/21 |
| MRR@6 | 0.929 |
| First citation accuracy, raw RAG baseline | 18/21 |
| First citation accuracy, guarded retrieval | 18/21 |
| Unsupported questions correctly abstained, baseline | 0/3 |
| Unsupported questions correctly abstained, guarded retrieval | 3/3 |

The corpus uses fictional policies and local lexical vectors in Qdrant local mode. The split contains four development prompts and 24 held-out prompts. The business suite separately probes diagnosis, range, connector eligibility, account restrictions and replay. The RAG baseline uses the same corpus and vector ranking without the secondary threshold and keyword check. It returns a clause and has no action or recovery tooling, so action outcomes are evaluated independently.

The held-out cases expose ranked ambiguity around low-battery guidance, fleet billing and contract cancellation. All three expected clauses were present in the retrieved set. The small authored corpus and synthetic questions limit generalization. This run does not measure provider grounding, production resolution rates, live voice latency or inference cost. Per-case observations and timings are in `evaluation/results/local-results.json`.
