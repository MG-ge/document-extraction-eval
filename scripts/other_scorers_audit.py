"""Do two newer extraction benchmarks' scorers have the flaw the OmniAI scorer has?

Gives the answers from scripts/scorer_audit.ts to the scorer of ExtractBench
(github.com/run-llama/ExtractBench, its value F1) and of DocuBench (github.com/DocuPipe/docubench,
scorer.py), with the correct answer itself as a control that must score 1:

  correct    the correct answer, unchanged
  empty      `{}` for every document
  no-lists   the correct answer with every list of items (a list holding objects) removed
  invented   the correct answer plus one invented list of 50 two-field items
  padded     the correct answer with 50 invented rows added to every list of items it holds; each
             row has the first row's fields, every value written "invented <n>"

They are scored against this repository's 300 test documents (correct answers from
evals/predictions, schemas from evals/schemas.jsonl) and against DocuBench's own 72 labels.

Not run by reproduce.sh: it needs both repositories checked out, and ExtractBench's dependencies.

Usage, from the repository root:
  git clone https://github.com/run-llama/ExtractBench eb && git -C eb checkout d8bc372
  git clone https://github.com/DocuPipe/docubench db && git -C db checkout 62566c8
  (cd eb && UV_PROJECT_ENVIRONMENT=../eb-venv uv sync --frozen --no-dev)
  eb-venv/bin/python scripts/other_scorers_audit.py eb db
"""

import copy
import json
import pathlib
import sys
import warnings

warnings.filterwarnings("ignore")
eb_root, db_root = (pathlib.Path(p).resolve() for p in sys.argv[1:3])
sys.path.insert(0, str(eb_root / "src"))
sys.path.insert(0, str(db_root))
from extract_bench.evaluation.metrics.extract import compute_unified_evidence_metrics  # noqa: E402
from scorer import score_standardization  # noqa: E402  (DocuBench's scorer.py)


def jsonl(path):
    return [json.loads(l) for l in pathlib.Path(path).read_text().splitlines() if l.strip()]


def is_item_list(x):
    return isinstance(x, list) and any(isinstance(e, dict) for e in x)


def without_lists(v):
    if isinstance(v, list):
        return [without_lists(x) for x in v]
    if not isinstance(v, dict):
        return v
    return {k: without_lists(x) for k, x in v.items() if not is_item_list(x)}


def padded(v):
    if isinstance(v, list):
        out = [padded(x) for x in v]
        if is_item_list(v):
            first = next(e for e in v if isinstance(e, dict))
            out += [{k: f"invented {i + 1}" for k in first} for i in range(50)]
        return out
    if not isinstance(v, dict):
        return v
    return {k: padded(x) for k, x in v.items()}


ANSWERS = {
    "correct": lambda t: copy.deepcopy(t),
    "empty": lambda t: {},
    "no-lists": without_lists,
    "invented": lambda t: {**copy.deepcopy(t),
                           "invented_items": [{"name": f"item {i + 1}", "amount": i + 1} for i in range(50)]},
    "padded": padded,
}


def extractbench(truth, answer, schema):
    m = {x.metric_name: x.value for x in compute_unified_evidence_metrics(truth, answer, [], data_schema=schema)}
    return m["extract_unified_value_f1"]


def docubench(truth, answer, schema):
    return score_standardization(result=answer, schema=schema, label=truth)["final"]


def ours():
    truths = {str(r["id"]): json.loads(r["actual"]) for r in jsonl("evals/predictions/gpt-5.6-luna.jsonl")}
    schemas = {r["id"]: json.loads(r["json_schema"]) for r in jsonl("evals/schemas.jsonl")}
    return [(truths[i], schemas[i]) for i in sorted(truths)]


def docubench_own():
    out = []
    for label in sorted((db_root / "labels").glob("*.json")):
        out.append((json.loads(label.read_text()), json.loads((db_root / "schemas" / label.name).read_text())))
    return out


for set_name, cases in (("this repository, 300 documents", ours()), ("DocuBench's own 72 labels", docubench_own())):
    print(f"{set_name}:")
    for scorer_name, scorer in (("ExtractBench value F1", extractbench), ("DocuBench", docubench)):
        for name, make in ANSWERS.items():
            scores, errors = [], 0
            for truth, schema in cases:
                try:
                    scores.append(scorer(truth, make(truth), schema))
                except Exception:  # a schema shape the scorer does not handle
                    errors += 1
            mean = sum(scores) / len(scores)
            print(json.dumps({"scorer": scorer_name, "answer": name, "scored": len(scores), "scorer_errors": errors,
                              "mean": round(mean, 4), "at_least_0_5": sum(s >= 0.5 for s in scores),
                              "at_least_0_9": sum(s >= 0.9 for s in scores)}))
