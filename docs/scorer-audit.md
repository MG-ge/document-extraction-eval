# Two scorer questions: how they were found, narrowed down and settled

A benchmark score is only as good as the code that computes it. Before comparing models, this
project tested the scorers themselves. Two questions came out of that. The first was a real bug
with a one-line fix. The second looked like a bug and turned out to be a design choice, which
the benchmark's maintainers confirmed. Both are written up here because how a question gets
settled matters as much as the answer.

## The method: answers whose right score is known

Reading a scorer's code first invites reading it the way its author meant it. So each scorer was
first given answers whose correct score is obvious, and only the surprises were traced into code:

- the correct answer itself, which must score 1.0 (the control);
- an empty answer `{}`, which should score near 0;
- the correct answer with every list of items removed, which should lose those items;
- the correct answer plus an invented list, which should lose precision;
- the correct answer with invented rows added inside its lists.

Each of these is built from the 300 test documents' correct answers, so no model run is needed.
The code is [`scripts/scorer_audit.ts`](../scripts/scorer_audit.ts) and
[`scripts/other_scorers_audit.py`](../scripts/other_scorers_audit.py).

## 1. OmniAI: whole lists that exist on one side are not counted

**Symptom.** The empty answer scored 0.627 on the official OmniAI scorer. The answer with every
list removed scored a perfect 1.000, and so did the answer with 50 invented list items.

**Narrowing it down.** Invented rows inside a list that exists on both sides were charged
normally (0.216), so the scorer could see list items in general. The flaw had to be in lists
present on only one side. The scorer diffs the two answers with the `json-diff` library, which
reports such a list as `key__deleted: [...]` or `key__added: [...]`. In the scorer's
`countChanges`, every array is sent to the array branch first. That branch expects
`[operation, element]` pairs. The items of a one-sided list are plain objects, so it skips every
one of them, and the `__deleted` / `__added` handling further down never sees them.

**Fix and check.** One line: keep `__deleted` and `__added` keys out of the array branch. The
benchmark's own 20 tests still pass with it. This repository keeps the official file
byte-identical and adds the missing count beside it, in `scorer/counted_accuracy.ts`. On all
five models' answers in both case modes (3,000 scorings), the one-line fix and the counted score
agree exactly.

**Effect.** The large models move by under one point and keep their order. The small Qwen model
drops more than eight points, because its broken answers were scored as empty ones and an empty
answer earned partial credit.

**Reported upstream?** An issue was drafted on 4 Oct 2026 but not posted: the benchmark
repository has had no commit since 21 Oct 2025. The finding and the fix are public in this
repository's README.

## 2. ExtractBench: an invented list under a new key costs almost nothing

**Symptom.** Newer scorers were checked for the same flaw. ExtractBench (commit `d8bc372`)
charged correctly for missing lists and for invented rows. But the correct answer plus one
invented 50-item list under a key no schema has still scored 0.977 on average.

**Narrowing it down.** The scorer's comment on `score_root` said a key outside the schema is
kept and scored as one cell. That would make an off-schema key holding 50 records cost the same
as one holding a single string. To test exactly that, a two-row toy document was scored at
commit `530fe12`:

| Prediction | Value precision | Value recall | Value F1 |
|---|---|---|---|
| Correct answer | 1.0000 | 1.0000 | 1.0000 |
| + off-schema key holding one string | 0.8333 | 1.0000 | 0.9091 |
| + off-schema key holding 50 invented rows | 0.8333 | 1.0000 | 0.9091 |
| + the same 50 rows inside the schema's list | 0.0476 | 1.0000 | 0.0909 |

The same 50 invented records cost 0.82 F1 inside the schema and nothing extra beside it.

**Asking, not asserting.** The behaviour might be intended, so the issue
([run-llama/ExtractBench#94](https://github.com/run-llama/ExtractBench/issues/94), 24 Oct 2026)
gave the toy table, a script to reproduce it, two possible fixes, and the question of whether
one cell per off-schema key was the intent.

**Answer.** A maintainer reproduced the numbers at `530fe12` and explained that it is intended.
Value F1 is defined over schema keys only. When they sampled real model answers, an extra key was
mostly a schema key with a slightly wrong name, so the real key was missing and recall already
charged for it. Counting the misnamed key per value would charge the same mistake twice, and
would also penalise harmless extra keys such as notes. They documented the rule in the code
(commit `cbd8d9c`, 26 Oct) and closed the issue.

**What changed here.** No score changed: the README already reported the 0.977 as measured. It
now cites the maintainers' answer next to that number. Their reasoning holds for the common case;
the case in the issue, a system inventing whole records beside the schema, is possible for
free-form outputs but was not checked against any real leaderboard answers.

## What carried over

- Test a scorer with answers whose right score is known before reading its code.
- Use the correct answer as a control, so a broken harness cannot pass as a finding.
- Pin the commit and shrink the case to the smallest one that shows the behaviour.
- When behaviour might be a design choice, ask with evidence rather than file it as a bug.
