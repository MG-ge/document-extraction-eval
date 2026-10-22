"""Review routing: which answers can go through unchecked, and which should a person read?

Uses only stored answers, no new model run. The answer under test is `gpt-5.6-luna`'s (18 Sep),
null-filled from the schema as in scripts/null_fill.py (missing fields and "" written as null).
Each document gets three signals, computed without the correct answer:

- disagree     share of fields where Gemini 3.8 Flash's answer (18 Sep, filled the same way)
               differs from Luna's: 1 minus the counted score of Luna's answer scored against
               Gemini's as if Gemini's were correct. 1 when Gemini's answer is not valid JSON.
- not_in_text  share of Luna's filled-in values (strings and numbers, not true/false) that do not
               appear in the document's text (evals/texts.jsonl), after lower-casing, removing
               Markdown backslashes and white space, and trying common number spellings (with and
               without the minus sign, as a percentage). A value the schema lists as an allowed
               value (`enum`) is not looked for.
- left_out     fields the null-fill had to add, as a share of the answer's fields after filling.

A document is sent to a person when any signal is above its threshold; otherwise it passes.
Two error counts per document:

- counted      fields lost on the counted score, (1 - score) x fields. This includes fields where
               the correct answer is itself wrong or the document allows both readings.
- model        fields of Luna's real-value errors that the hand reading (scripts/error_reading.py)
               judged the model's own mistake: the document clearly supports the correct answer.

The 300 documents are split in two by a seeded shuffle. The thresholds are chosen on the first
half only, two ways: (a) the most documents passed while the counted error rate among them stays
at or under a target; (b) the fewest documents sent to a person while they still hold a set
share of the model's own mistakes. They are then applied, unchanged, to the second half.

The targets (1% and 0.5% of fields wrong; 80% of mistakes caught) are choices, not
measurements. Intervals are 95% bootstrap intervals over the second half's documents (each draw
resamples whole documents, so the fields of one document stay together).

Usage: python3 scripts/review_routing.py   (run from the repository root; needs bun)
"""

import hashlib
import itertools
import json
import pathlib
import random
import re
import subprocess
import sys

from error_reading import ALL, REAL, RULES, examples

ANSWER, SECOND = "gpt-5.6-luna", "gemini-3.8-flash"
SIGNALS = ("disagree", "not_in_text", "left_out")
TARGETS = (0.01, 0.005)
CATCH = 0.8
DRAWS, SEED = 10_000, 20261004


def jsonl(path):
    return [json.loads(l) for l in pathlib.Path(path).read_text().splitlines() if l.strip()]


split = json.loads(pathlib.Path("evals/eval_split_v1.json").read_text())
hashes = {str(d["id"]): d for d in split["documents"]}
schemas, texts = {}, {}
for r in jsonl("evals/schemas.jsonl"):
    if hashlib.sha256(r["json_schema"].encode()).hexdigest() != hashes[r["id"]]["schema_sha256"]:
        sys.exit(f"evals/schemas.jsonl: document {r['id']} does not match the split's hash")
    schemas[r["id"]] = json.loads(r["json_schema"])
for r in jsonl("evals/texts.jsonl"):
    if hashlib.sha256(r["text"].encode()).hexdigest() != hashes[r["id"]]["text_sha256"]:
        sys.exit(f"evals/texts.jsonl: document {r['id']} does not match the split's hash")
    texts[r["id"]] = r["text"]
ids = sorted(hashes, key=int)
if set(schemas) != set(ids) or set(texts) != set(ids):
    sys.exit("evals/schemas.jsonl or evals/texts.jsonl does not cover exactly the 300 test documents")


def fill(value, schema, counts):
    if isinstance(value, dict) and isinstance(schema.get("properties"), dict):
        for key, sub in schema["properties"].items():
            if key not in value:
                value[key] = None
                counts["left_out"] += 1
            else:
                value[key] = fill(value[key], sub, counts)
    elif isinstance(value, list) and isinstance(schema.get("items"), dict):
        value = [fill(v, schema["items"], counts) for v in value]
    elif value == "":
        return None
    return value


def filled(model):
    out = {}
    for r in jsonl(f"evals/predictions/{model}.jsonl"):
        counts = {"left_out": 0}
        try:
            answer = fill(json.loads(r["predicted"]), schemas[str(r["id"])], counts)
        except (json.JSONDecodeError, TypeError):
            answer = None
        out[str(r["id"])] = {"actual": r["actual"], "answer": answer, "left_out": counts["left_out"]}
    return out


def score(pairs):
    feed = "\n".join(json.dumps({"id": i, "actual": a, "predicted": p}) for i, a, p in pairs)
    p = subprocess.run(["bun", "scorer/score.ts", "-"], input=feed, capture_output=True, text=True)
    if p.returncode != 0:
        sys.exit(p.stderr)
    return {str(r["id"]): r for r in map(json.loads, p.stdout.splitlines())}


def leaves(v):
    if isinstance(v, dict):
        for x in v.values():
            yield from leaves(x)
    elif isinstance(v, list):
        for x in v:
            yield from leaves(x)
    elif v is not None and not isinstance(v, bool):
        yield v


def slots(v):
    """Every field position in an answer, null included."""
    if isinstance(v, dict):
        return sum(slots(x) for x in v.values())
    if isinstance(v, list):
        return sum(slots(x) for x in v)
    return 1


def enums(schema):
    out = set()
    if isinstance(schema, dict):
        if isinstance(schema.get("enum"), list):
            out |= {squash(str(e)) for e in schema["enum"]}
        for x in schema.values():
            out |= enums(x)
    elif isinstance(schema, list):
        for x in schema:
            out |= enums(x)
    return out


def squash(s):
    return re.sub(r"\s+", "", s.replace("\\", "").lower())


def spellings(v):
    if isinstance(v, str):
        return {squash(v)}
    out = set()
    for n in {v, abs(v), round(v * 100, 6), round(abs(v) * 100, 6)}:
        if isinstance(n, float) and n.is_integer():
            n = int(n)
        out |= {str(n), f"{n:,}", f"{n:,.2f}", f"{n:.2f}"}
    return {squash(s) for s in out}


luna, gemini = filled(ANSWER), filled(SECOND)
truth = score((i, luna[i]["actual"], luna[i]["answer"] if luna[i]["answer"] is not None else "") for i in ids)
versus = score((i, gemini[i]["answer"], luna[i]["answer"]) for i in ids if gemini[i]["answer"] is not None)

mistakes = dict.fromkeys(ids, 0)
for e in examples(ANSWER):
    if e["type"] not in REAL:
        continue
    hits = [r for r in RULES if e["id"] in r[0] and (r[1] is ALL or ANSWER in r[1]) and re.search(r[2], e["path"])]
    if len(hits) != 1:
        sys.exit(f"doc {e['id']} {e['path']}: {len(hits)} hand-reading rules match")
    if hits[0][3] == "model":
        mistakes[str(e["id"])] += e.get("fields", 1)

docs = {}
for i in ids:
    allowed = enums(schemas[i])
    values = [v for v in leaves(luna[i]["answer"]) if not (isinstance(v, str) and squash(v) in allowed)]
    text = squash(texts[i])
    missing = sum(1 for v in values if not any(s and s in text for s in spellings(v)))
    fields = truth[i]["total_fields"]
    docs[i] = {
        "disagree": 1 - versus[i]["score_counted_loose"] if i in versus else 1.0,
        "not_in_text": missing / len(values) if values else 0.0,
        "left_out": luna[i]["left_out"] / max(1, slots(luna[i]["answer"])),
        "fields": fields,
        "errors": (1 - truth[i]["score_counted_loose"]) * fields,
        "mistakes": mistakes[i],
    }

order = list(ids)
random.Random(SEED).shuffle(order)
first, second = order[:150], order[150:]


def passed(sample, rule):
    return [i for i in sample if all(docs[i][s] <= rule[s] for s in SIGNALS)]


def rates(sample, rule):
    """Share of documents sent to a person, counted error rate among those passed,
    share of counted errors and of the model's own mistakes that were sent to a person."""
    # A bootstrap sample can hold a document more than once, so count by position, not by id.
    ok = [all(docs[i][s] <= rule[s] for s in SIGNALS) for i in sample]
    fields = sum(docs[i]["fields"] for i, k in zip(sample, ok) if k)
    wrong = sum(docs[i]["errors"] for i, k in zip(sample, ok) if k)
    total_wrong = sum(docs[i]["errors"] for i in sample)
    total_mistakes = sum(docs[i]["mistakes"] for i in sample)
    sent_mistakes = sum(docs[i]["mistakes"] for i, k in zip(sample, ok) if not k)
    return (1 - sum(ok) / len(sample), wrong / fields if fields else 0.0,
            1 - wrong / total_wrong if total_wrong else 1.0,
            sent_mistakes / total_mistakes if total_mistakes else 1.0)


def candidates(signal):
    values = sorted(docs[i][signal] for i in first)
    return [-1.0] + sorted({values[min(len(values) - 1, round(q / 20 * (len(values) - 1)))] for q in range(21)}) + [float("inf")]


def choose(used, ok, better):
    grid = [candidates(s) if s in used else [float("inf")] for s in SIGNALS]
    best = None
    for combo in itertools.product(*grid):
        rule = dict(zip(SIGNALS, combo))
        r = rates(first, rule)
        if ok(r) and (best is None or better(r) > best[0]):
            best = (better(r), rule)
    return best[1] if best else None


def interval(rule, k):
    rng = random.Random(SEED)
    draws = sorted(rates(rng.choices(second, k=len(second)), rule)[k] for _ in range(DRAWS))
    return draws[int(0.025 * DRAWS)], draws[int(0.975 * DRAWS) - 1]


def show(x):
    return "off" if x == float("inf") else "all" if x < 0 else f"{x:.3f}"


def summary(label, rule):
    if rule is None:
        print(f"  {label}: no rule on the first half")
        return
    a, b = rates(first, rule), rates(second, rule)
    print(f"  {label}: thresholds {', '.join(f'{x} {show(rule[x])}' for x in SIGNALS)}; first half sent {a[0]:.0%};"
          f" second half sent {b[0]:.0%}, counted error among passed {b[1]:.2%},"
          f" counted errors sent {b[2]:.0%}, model's own mistakes sent {b[3]:.0%}")


everything = dict.fromkeys(SIGNALS, float("inf"))
print(f"First half: {len(first)} documents, {sum(docs[i]['mistakes'] for i in first)} fields of the model's own mistakes;"
      f" second half: {len(second)} documents, {sum(docs[i]['mistakes'] for i in second)}.")
print("Thresholds chosen on the first half, applied to the second (all three signals available):")
for target in TARGETS:
    summary(f"counted error among passed <= {target:.1%}", choose(SIGNALS, lambda r, t=target: r[1] <= t, lambda r: (-r[0], -r[1])))
summary(f"{CATCH:.0%} of the model's own mistakes sent", choose(SIGNALS, lambda r: r[3] >= CATCH, lambda r: (-r[0], r[3])))

# Rules fixed before looking at any score: nothing is fitted, so all 300 documents are used.
ids_all = list(ids)


def fixed_interval(rule, k):
    rng = random.Random(SEED)
    draws = sorted(rates(rng.choices(ids_all, k=len(ids_all)), rule)[k] for _ in range(DRAWS))
    return draws[int(0.025 * DRAWS)], draws[int(0.975 * DRAWS) - 1]


off = float("inf")
FIXED = [
    ("no review", dict.fromkeys(SIGNALS, off)),
    ("any disagreement", {"disagree": 0.0, "not_in_text": off, "left_out": off}),
    ("any value not in the text", {"disagree": off, "not_in_text": 0.0, "left_out": off}),
    ("any field left out", {"disagree": off, "not_in_text": off, "left_out": 0.0}),
    ("any of the three", dict.fromkeys(SIGNALS, 0.0)),
]
print("\nRules fixed in advance, all 300 documents (send the document when the signal is above 0):")
print("| Rule | Documents sent | Counted error among passed | Counted errors sent | Model's own mistakes sent (of 39 fields) |")
print("|---|---|---|---|---|")
for name, rule in FIXED:
    r = rates(ids_all, rule)
    iv = [fixed_interval(rule, k) for k in range(4)]
    caught = sum(docs[i]["mistakes"] for i in ids_all if i not in set(passed(ids_all, rule)))
    print(f"| {name} | {r[0]:.0%} [{iv[0][0]:.0%}, {iv[0][1]:.0%}] | {r[1]:.2%} [{iv[1][0]:.2%}, {iv[1][1]:.2%}] |"
          f" {r[2]:.0%} [{iv[2][0]:.0%}, {iv[2][1]:.0%}] | {caught} ({r[3]:.0%}) [{iv[3][0]:.0%}, {iv[3][1]:.0%}] |")

print("\nDocuments holding the model's own mistakes, with their signals:")
for i in sorted((i for i in ids if docs[i]["mistakes"]), key=lambda i: (-docs[i]["mistakes"], int(i))):
    half = "first" if i in first else "second"
    print(f"  {i} ({half} half): {docs[i]['mistakes']} fields;"
          f" {', '.join(f'{x} {docs[i][x]:.3f}' for x in SIGNALS)}")
