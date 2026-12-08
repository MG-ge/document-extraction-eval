"""How small a gap between two models these 300 documents can detect, and how much of the noise
comes from the model answering differently on a second run.

Minimum detectable effect (Miller 2024, "Adding Error Bars to Evals", eq. 10, one answer per model
and document): delta = (z_{alpha/2} + z_beta) * sqrt(Var(d) / n), where d is the per-document score
difference between the two models. With one run per model, Var(d) already holds both kinds of
noise: which documents were drawn, and how each model happened to answer them. The 95% intervals
in bootstrap.py therefore include run-to-run noise too; one run cannot average it away.

Run-to-run noise is shown by the API re-run of gpt-5.6-luna: the per-document differences between
two runs of the same model and prompt, set beside the per-document differences between two models.
When the first variance is as large as the second, most of what separates two models on a document
is how each happened to answer that time. Only Luna was re-run through the same API route.

Usage: python3 scripts/power.py   (run from the repository root)
"""

import json
import pathlib
import statistics

from bootstrap import PAIRS
from multiplicity import ALPHA, COMPARISONS

POWER = 0.80
z = statistics.NormalDist().inv_cdf


def scores(run, key):
    rows = (json.loads(l) for l in pathlib.Path(f"evals/per_document/{run}.jsonl").open() if l.strip())
    return {str(r["id"]): r[key] for r in rows}


def diffs(a, b, key):
    sa, sb = scores(a, key), scores(b, key)
    return [sa[i] - sb[i] for i in sorted(sa)]


def mde(var, n, alpha):
    return (z(1 - alpha / 2) + z(POWER)) * (var / n) ** 0.5


for key, name in (("score_loose", "official"), ("score_counted_loose", "counted")):
    rerun = statistics.variance(diffs("gpt-5.6-luna__api-rerun", "gpt-5.6-luna", key))
    print(f"{name}: variance of per-document differences, gpt-5.6-luna against its own API re-run {rerun:.5f}")
    for a, b in PAIRS:
        d = diffs(a, b, key)
        n, var = len(d), statistics.variance(d)
        print(f"  {a} minus {b}: observed {sum(d) / n:+.4f}; smallest gap detectable 80% of the time"
              f" {mde(var, n, 0.05):.4f} at 95%, {mde(var, n, ALPHA):.4f} corrected for {COMPARISONS};"
              f" variance of per-document differences {var:.5f}")
