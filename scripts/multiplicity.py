"""The paired comparisons the README reports, and an interval corrected for all of them at once.

The README quotes 18 paired differences, each with a 95% bootstrap interval:
  6  model pairs, official and counted score       (scripts/bootstrap.py, PAIRS)
  3  prompt v2 minus v1, official score            (scripts/bootstrap.py, LAST_PASS_PAIRS)
  3  prompt v2 minus code-filled v1, official      (scripts/null_fill.py)
  6  re-run minus stored run, official and counted (scripts/calibrate.py)

Each 95% interval alone has a 5% chance of excluding zero when there is no real gap, so across
18 about one such miss is expected. The corrected interval (Bonferroni) is taken from the same
sorted bootstrap means at the 1 - 0.05/18 level, so the published 95% intervals do not change.
With 10,000 draws each tail of the corrected interval rests on 13 draws: read it as a check of
which verdicts survive, not as a precise bound.
"""

COMPARISONS = 18
ALPHA = 0.05 / COMPARISONS


def corrected(sorted_means):
    """Bonferroni interval for COMPARISONS comparisons from already sorted bootstrap means."""
    draws = len(sorted_means)
    return sorted_means[int(ALPHA / 2 * draws)], sorted_means[int((1 - ALPHA / 2) * draws) - 1]


def label(sorted_means):
    lo, hi = corrected(sorted_means)
    return f"corrected for {COMPARISONS} [{lo:+.4f}, {hi:+.4f}]"
