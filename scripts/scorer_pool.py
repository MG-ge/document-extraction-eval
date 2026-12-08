"""Run scorer/score.ts on many inputs at once, one bun process per input, on every core.

Each scoring is independent and single-threaded, so running them side by side changes no score:
results come back in the order the inputs were given. Exits with the scorer's error output if
any scoring fails.
"""

import concurrent.futures
import os
import subprocess
import sys


def score_all(jobs):
    """jobs: list of (path, text); path is a file to score, or None to send text on standard input.
    Returns the finished processes, in the same order."""

    def one(job):
        path, text = job
        args = ["bun", "scorer/score.ts", path if path else "-"]
        p = subprocess.run(args, input=text, capture_output=True, text=True)
        if p.returncode != 0:
            sys.exit(p.stderr)
        return p

    with concurrent.futures.ThreadPoolExecutor(max_workers=os.cpu_count() or 1) as pool:
        return list(pool.map(one, jobs))
