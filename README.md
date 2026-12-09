# Document extraction with seven LLMs, and a benchmark scorer that rewards leaving things out

[![reproduce](https://github.com/MG-ge/document-extraction-eval/actions/workflows/reproduce.yml/badge.svg)](https://github.com/MG-ge/document-extraction-eval/actions/workflows/reproduce.yml)

This project measures how well current language models turn a business document's text into
the fields a JSON schema asks for: invoices, bank statements, leases, tax forms. Every model got
each document's correct text, not its image, so reading a scan is not part of the test.

On the way it checks the benchmark's own scorer, finds a flaw in it, and fixes it with one line.
Every number below is printed by a script in this repository and rechecked by GitHub on every
change, with no API keys needed.

## What it found

1. **The cheapest large model is not measurably behind the best, at 70% less cost.** On 300
   documents, `gpt-5.6-luna` scores 0.937 and Gemini 3.8 Flash 0.945. The gap is within
   measurement error, and Luna costs €0.27 for all 300 documents against Gemini's €0.89. This
   test reliably detects a gap between these two only from about 1.3 points up.
2. **The benchmark's scorer rewards leaving things out.** An empty answer scores 0.627, and an
   answer with every list of line items removed scores a perfect 1.000. One line of code fixes it.
3. **Most lost points are not reading mistakes.** For the large models, about 80% of the lost
   score is how an empty field is written. Apart from one Gemini answer that is not valid JSON,
   each gets only about 40 of 22,176 fields really wrong, as judged by an LLM against the text.
4. **One sentence in the prompt is worth up to five points.** Telling the model to write `null`
   for empty fields lifts `gpt-6.1-sol` from 0.941 to 0.991. Filling the gaps by code, from the
   schema alone, works as well, and better for a model that ignored the sentence.
5. **A second model finds most real mistakes.** Sending a document to a person whenever a second
   model disagrees sends 14% of documents and catches 30 of the 39 fields the cheap model got wrong.
6. **300 documents reliably tell two models apart only when they differ by about one point or
   more.** Two runs of the same model differ document by document about as much as two different
   models do.

## Setup

- **Data:** the [OmniAI OCR benchmark](https://huggingface.co/datasets/getomni-ai/ocr-benchmark)
  (MIT licence, version of 21 Feb 2025). Each document comes with its correct text, a JSON schema
  and the correct JSON answer.
- **Test set:** 300 of its 1,000 documents, chosen by a seeded draw stratified by document type
  and frozen before any model ran: 31 document types, 22,176 fields. The IDs and a SHA-256 hash
  of each document's image, text, schema and answer are in
  [`evals/eval_split_v1.json`](evals/eval_split_v1.json) (fingerprint `2ed8fd9b1e0348df`).
- **Runs:** one run per model on 18 Sep 2026, up to 16,384 output tokens. Gemini ran at
  temperature 0. The OpenAI requests set no temperature, although their run files say 0. Neither
  set a reasoning level, so each ran at its API's default, medium. The two laptop models ran
  greedy with thinking off. Every model except NuExtract got the same prompt:

  > **System:** You extract structured data from documents. You are given the text of one
  > document and a JSON schema. Reply with one JSON object that matches the schema and contains
  > what the document says. Reply with the JSON object and nothing else: no explanation, no
  > code fence.
  >
  > **User:** JSON schema: `{schema}` Document: `{text}` Return only the JSON object described
  > by the schema.

  A code fence or a thinking block around the answer was stripped. Anything else that is not
  valid JSON scores as an empty answer.
- **Score:** the share of fields right, ignoring upper and lower case; 1.0 is every field right.
  The **official** score is the benchmark's own code, copied in unchanged
  ([`scorer/official_json_accuracy.ts`](scorer/official_json_accuracy.ts)). The **counted** score
  is the same arithmetic with the flaw below fixed
  ([`scorer/counted_accuracy.ts`](scorer/counted_accuracy.ts)).

## Results

Prices are each supplier's list price on 18 Sep 2026, at the ECB rate of 1.1481 dollars per euro.
The two open models ran on an Apple M4 Pro laptop at no per-token cost. Higher scores are better.

| Model | Official score | Counted score | Answers not valid JSON | € for all 300 documents | Median seconds per document |
|---|---|---|---|---|---|
| Gemini 3.8 Flash (Google) | 0.9446 | 0.9380 | 1 | 0.89 | 3.25 |
| `gpt-5.6-terra` (OpenAI, mid-priced) | 0.9380 | 0.9347 | 0 | 2.45 | 3.44 |
| `gpt-5.6-luna` (OpenAI, cheapest) | 0.9372 | 0.9338 | 0 | 0.27 | 3.24 |
| Qwen 3.5 4B, 8-bit, untrained | 0.8179 | 0.7351 | 25 | 0.00 | 9.86 |
| NuExtract3 4B, Q8, a specialised extraction model | 0.7728 | 0.7695 | 0 | 0.00 | 16.79 |

**Are the large models' gaps real?** Each gap below is the mean per-document difference, with a
95% interval from a paired bootstrap: the 300 documents resampled 10,000 times, the same documents
for both models in each draw ([`scripts/bootstrap.py`](scripts/bootstrap.py)). An interval that
contains zero means the gap is within measurement error.

| Comparison | Official score gap, 95% interval | Counted score gap, 95% interval |
|---|---|---|
| Gemini 3.8 Flash minus `gpt-5.6-luna` | +0.0074 [−0.0007, +0.0175] | +0.0041 [−0.0058, +0.0148] |
| Gemini 3.8 Flash minus `gpt-5.6-terra` | +0.0066 [+0.0022, +0.0120] | +0.0033 [−0.0043, +0.0101] |
| `gpt-5.6-terra` minus `gpt-5.6-luna` | +0.0009 [−0.0060, +0.0096] | +0.0009 [−0.0061, +0.0098] |

Only one interval excludes zero: on the official score, Gemini beats `gpt-5.6-terra`. Once
missing lists are counted, that lead is within error too.

- **Many comparisons at once.** This README and [`docs/analysis.md`](docs/analysis.md) quote 18
  paired differences with 95% intervals (listed in
  [`scripts/multiplicity.py`](scripts/multiplicity.py)). Across 18, about one could exclude zero by
  chance alone, so the scripts also print each interval corrected for all 18 at once (Bonferroni,
  from the same draws). No conclusion changes; the closest call is the Gemini lead above,
  corrected to [+0.0006, +0.0152].
- **How small a gap could be seen.** With 300 documents, the smallest gap between two large models
  that this test would detect 80% of the time is 0.7 to 1.5 points, depending on the pair
  ([`scripts/power.py`](scripts/power.py), following
  [Miller 2024](https://arxiv.org/abs/2411.00640)). A smaller real gap is often missed, so an
  interval that contains zero does not show that two models are level.
- **Run-to-run noise is large per document.** `gpt-5.6-luna` was run twice through the API. Its
  per-document differences from itself vary about as much as the differences between two models
  (variance 0.0051 against 0.0019 to 0.0064, official score). The means hardly move (+0.0013 for
  the rerun), and the intervals above already include this noise, since each model ran once.

Long documents are where every model drops. Over 150 fields per answer, `gpt-5.6-terra` scores
0.80, the untrained Qwen 0.76 and NuExtract 0.65 (`by_answer_size` in each `evals/<model>.json`).

## The scorer finding

The official scorer does not count a list that exists on only one side. Each answer below is
wrong, so a sound scorer should mark it well below 1. Scored against all 300 correct answers
([`scripts/scorer_audit.ts`](scripts/scorer_audit.ts)):

| Answer given for every document | Official score | Counted score |
|---|---|---|
| `{}`, an empty answer | 0.627 | 0 |
| The correct answer with every list of items removed | 1.000 | 0.333 |
| The correct answer plus 50 invented list items | 1.000 | 0.079 |
| The correct answer with 50 invented rows added to each of its lists | 0.216 | 0.216 |

With the official scorer, the empty answer scores 0.5 or more on 199 of the 300 documents and 0.9
or more on 144. Invented rows inside a list that exists on both sides are counted, so the flaw is
only in lists present on one side. The 63 documents with no list keep 1.000 on the last row.

**Cause.** The scorer compares answers with [json-diff](https://www.npmjs.com/package/json-diff),
which reports a missing list as `key__deleted: [...]` and an invented one as `key__added: [...]`.
In `countChanges`, every array goes to the array branch first. That branch expects
`[operation, element]` pairs. The items of a one-sided list are plain objects, so it skips every
one, and the `__deleted` / `__added` handling further down never sees them.

**Fix.** One line:

```diff
-      if (Array.isArray(value)) {
+      if (Array.isArray(value) && !key.endsWith('__deleted') && !key.endsWith('__added')) {
```

The benchmark's own 20 tests still pass with it. This repository keeps the official file
unchanged and adds the missing count beside it, so both numbers can be reported. On all five
models' answers in both case modes (3,000 scorings), the one-line fix and the counted score agree.

**Effect.** The three large models move by under one point and keep their order. The untrained
Qwen drops from 0.818 to 0.735. It often writes broken JSON, an unparseable answer scores as an
empty one, and under the official scorer an empty answer still earns partial credit.

**Why it matters.** A leaderboard on this scorer overstates models that drop or garble whole
lists. Used as a training reward, it would teach a model to leave out line items, the hardest
part of most business documents. How the cause was found, step by step:
[`docs/scorer-audit.md`](docs/scorer-audit.md).

## Two newer scorers do not have this flaw

The same answers went to the scorers of two newer benchmarks:
[ExtractBench](https://github.com/run-llama/ExtractBench) (value F1, commit `d8bc372`) and
[DocuBench](https://github.com/DocuPipe/docubench) (`scorer.py`, `62566c8`). The correct answer is
the control and scores 1.000 on both; every answer below is wrong, so lower is the right
result. Means over the 300 documents
([`scripts/other_scorers_audit.py`](scripts/other_scorers_audit.py)):

| Answer given for every document | OmniAI, official | ExtractBench | DocuBench |
|---|---|---|---|
| `{}`, an empty answer | 0.627 | 0.000 | 0.003 |
| The correct answer with every list of items removed | 1.000 | 0.381 | 0.386 |
| The correct answer plus 50 invented list items | 1.000 | 0.977 | 1.000 |
| The correct answer with 50 invented rows added to each of its lists | 0.216 | 0.475 | 0.348 |

- **Both charge for missing lists and for invented rows.** On DocuBench's own 72 labels the
  pattern is the same: the empty answer scores 0.000 on both, the answer without lists 0.260 and
  0.199.
- **Both mostly ignore a key the schema does not define.** The invented list sits under such a
  key, so DocuBench, which scores only schema fields, gives it full marks, and ExtractBench takes
  about two points off. ExtractBench's maintainers reproduced this and confirmed it is intended
  ([issue #94](https://github.com/run-llama/ExtractBench/issues/94)): in their sampled answers an
  extra key was mostly a misnamed schema key, whose real value recall already charges for.
- **They weigh invented rows differently.** Fifty extra rows cost more on DocuBench, which divides
  each list's score by the longer of the two lists.

This script is not part of `reproduce.sh`, since it needs both repositories and ExtractBench's
dependencies installed. Its docstring has the commands.

## Where the points go, briefly

Full tables, the error judgements and the review-routing test are in
[`docs/analysis.md`](docs/analysis.md).

- **Empty fields.** The correct answers write a blank field as `null`. The large models mostly
  leave such a field out (2,619 to 2,713 fields each) or write `0`, `""` or `{}` (365 to 447).
  Every field they left out is optional in its schema and the prompt never said how to write an
  empty field, so these answers are valid. They cost 4.8 to 5.3 of the 6.2 to 6.6 points lost.
- **Real mistakes.** Claude, an LLM, checked every real-value error of the three large models
  against the document's text, one written rule per judgement in
  [`scripts/error_reading.py`](scripts/error_reading.py). Apart from one Gemini answer that is not
  valid JSON, each model got 38 to 41 fields wrong. Twelve fields are the answer key's own errors,
  and 58 to 80 are readings the document allows either way.
- **One sentence, or a few lines of code.** Adding "Include every field the schema defines; when
  the document gives no value for a field, write null" raised `gpt-6.1-sol` by +0.0503 and Gemini
  by +0.0445. Adding the missing fields as `null` by code, from the schema alone, did as well for
  both. `gpt-6-luna` still left out 2,156 fields after the sentence, and for it the code fill wins.
- **Which documents a person should read.** A second model's disagreement sends 14% of documents
  and catches 30 of the 39 fields `gpt-5.6-luna` got wrong. Checking whether each value appears in
  the text catches none: every mistake was real text put in the wrong field or left out.

## Decisions

- **Text in, not images.** Each model got the document's correct text, so a score gap is an
  extraction gap, not a reading gap. The price is that nothing here says how a full pipeline does
  on scans (see Limits).
- **The official scorer stays byte-identical; the count is added beside it.** Patching the
  benchmark's file would have made these scores incomparable with anyone else's. Keeping it
  unchanged gives both numbers, and the check that the one-line fix and the counted score agree on
  all 3,000 scorings ties the two together.
- **The test set was frozen and hashed before the first run.** Nothing was tuned on those 300
  documents. The one place a fitted rule was tried, the review-routing thresholds, fitted on half
  the documents and tested on the other half. It failed, and the result is reported.

## How I used AI

- [Claude Code](https://claude.com/claude-code) (Anthropic's coding agent) wrote the code, ran the
  scripts and drafted the text with me. Every commit carries its co-author line.
- Claude also made the error judgements: which of the large models' real-value errors were the
  model's, the answer key's, or a reading the document allows. I did not check them one by one.
- I set the questions and the rules before any run: the frozen split, text input, the official
  scorer kept unchanged, and every number in this README printed by a script in the repository.
- No result rests on the agent's word. `reproduce.sh` reruns every table from the stored answers,
  GitHub runs it on every push and weekly, and the official scorer's tests are the benchmark's
  own.
- Checking each claim against the scripts' output caught the agent's mistakes. An early README
  counted eight models where seven were scored (`91df0de`), and the first count of the error
  judgements said 60 documents and 105 pairs where it was 50 and 97 (`74a3457`). After the second,
  `error_reading.py` was changed to print both counts.

## What next

- **Read the images.** The same 300 documents read from their images would add the reading error
  a real pipeline has.
- **Enforce the schema instead of asking for it.** A provider's structured-output mode could stop
  omissions at the source. Published results are mixed: on ContextualAI's benchmark, also named
  ExtractBench, it lowered both validity and accuracy on large schemas
  ([§4.3](https://arxiv.org/html/2602.12247)); on 115 records of the Structured Output Benchmark it
  moved accuracy by −0.7 to +3.3 points ([§6.3](https://arxiv.org/html/2604.25359v1)). It has not
  been tested here against the code fill.
- **Several runs per model.** Averaging two or three runs per document would cut the run-to-run
  noise above and shrink the smallest detectable gap. It needs new paid runs.
- **A person checking the error judgements** in `scripts/error_reading.py`, starting with a
  random sample, to measure how often the LLM's verdicts hold.

## Limits

- **Text input only.** These scores say nothing about reading images.
- **One run per model.** A real gap under about one point is often missed (see Results).
- **An eighth model was not scored.** `gpt-6-astra` stopped at 236 of 300 documents when the API
  credit ran out.
- **The prompt change was tested on three models.** The code fill was applied to all of them.
- **Mostly tidy documents.** By the dataset's labels, 97 of the 300 are clean digital files, 95
  good scans, 79 poor scans and 29 photographs. With text input this split does not affect the
  scores.
- **NuExtract was run its maker's way, which may understate it.** It used its own template, not
  the shared prompt. Its schema converter rejected a non-standard `"type": "enum"` in 16 schemas,
  which were rewritten to the standard form, and it drops field descriptions (247 of the 300
  schemas have them).
- **Prices change.** The euro figures use 18 Sep 2026 list prices.
- **No model was trained here.** This is a measurement, not a fine-tuning result.
- **An LLM judged the errors, and no person checked them.** Claude decided, for each real-value
  error, whether the model, the answer key or neither was wrong. Nobody reviewed those verdicts
  one by one. Each is written out as a rule in `scripts/error_reading.py`, so any of them can be
  checked and disputed.

## Reproduce

Needs [Bun](https://bun.sh) 1.x and Python 3.9 or later. No API keys.

```bash
git clone https://github.com/MG-ge/document-extraction-eval
cd document-extraction-eval
./scripts/reproduce.sh
```

It installs the scorer's one dependency, runs its tests, re-scores every stored answer on every
core and checks each score against the published files. Then it prints every table in this README
and in `docs/analysis.md`, and checks that every error has a type and every large-model real-value
error a judgement. It takes about a minute on an Apple M4 Pro.

## Files

| Path | What it holds |
|---|---|
| `evals/eval_split_v1.json` | The frozen split: 300 test and 700 training IDs, hashes for the 300 |
| `evals/predictions/<run>.jsonl` | Every raw answer, with the correct answer, tokens and seconds |
| `evals/per_document/<run>.jsonl` | Every document's scores |
| `evals/<run>.json` | Each run's summary, cost and breakdowns |
| `evals/schemas.jsonl`, `evals/texts.jsonl` | The 300 test documents' schemas and correct text, hash-checked against the split |
| `evals/error_analysis.json` | Every model's errors by type, per document |
| `scorer/` | The official scorer (unchanged), the counted score, both test suites |
| `scripts/` | One script per table; `reproduce.sh` runs them all. `other_scorers_audit.py` runs apart |
| `src/summarize_eval.py` | Turned raw answers into the per-document and summary files |
| `docs/analysis.md` | Error analysis, prompt and code fixes, review routing, run routes |
| `docs/scorer-audit.md` | How the two scorer questions were found, narrowed down and settled |

## Licence

MIT ([LICENSE](LICENSE)). `scorer/official_json_accuracy.ts` is byte-identical to
`src/evaluation/json.ts` in [getomni-ai/benchmark](https://github.com/getomni-ai/benchmark) at
commit `cf84a584`, and its tests are that repository's with only the import path changed; both
are under the MIT licence in [`scorer/OMNI_LICENSE`](scorer/OMNI_LICENSE). The correct answers,
schemas and texts in `evals/` come from the
[getomni-ai/ocr-benchmark](https://huggingface.co/datasets/getomni-ai/ocr-benchmark) dataset, also
MIT.
