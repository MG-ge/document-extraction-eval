# Analysis: where the points go, how to fix them, and which answers to check

The detail behind the [README](../README.md)'s findings. Every table is printed by
`scripts/reproduce.sh`; each section names the script that prints it.

## Points lost, by type

Every error the counted score charges was sorted into a type by rule
([`scripts/error_analysis.ts`](../scripts/error_analysis.ts)). It walks the scorer's own diff, so
the types add up exactly to each document's score. Points lost out of 100, lower is better:

| Model | Points lost | An empty field written differently | A real value missing, extra or different | Answer not valid JSON | Same value, written differently |
|---|---|---|---|---|---|
| Gemini 3.8 Flash | 6.20 | 4.78 | 1.04 | 0.33 | 0.04 |
| `gpt-5.6-terra` | 6.53 | 5.31 | 1.20 | 0 | 0.02 |
| `gpt-5.6-luna` | 6.62 | 5.20 | 1.35 | 0 | 0.07 |
| Qwen 3.5 4B, untrained | 26.49 | 4.78 | 13.37 | 8.33 | 0 |
| NuExtract3 4B | 23.05 | 2.91 | 20.10 | 0 | 0.05 |

Each total is 100 × (1 − counted score); the type columns are rounded separately, so they can miss
the total by 0.01. Field and document counts per type are in
[`evals/error_analysis.json`](../evals/error_analysis.json).

**About 80% of the large models' lost score is how an empty field is written.** The correct
answers write a field the document leaves blank as `null`. The large models mostly leave such a
field out (2,619 to 2,713 fields each) or write `0`, `""` or `{}` instead (365 to 447). Every
field they left out is optional in its schema, and the prompt never said how to write an empty
field, so these answers are valid. The score counts them wrong only because the key is missing.

## The real-value errors, judged by an LLM

Claude, an LLM, checked every real-value error of the three large models, in 50 documents and 97
document-model pairs, against the document's text. No person reviewed the verdicts. Each judgement is a rule in
[`scripts/error_reading.py`](../scripts/error_reading.py), which checks that every error is
covered by exactly one rule. Fields, of 22,176:

| Whose error | Gemini 3.8 Flash | `gpt-5.6-terra` | `gpt-5.6-luna` |
|---|---|---|---|
| The model's: the document clearly supports the correct answer | 301 (263 from one answer that is not valid JSON) | 41 | 39 |
| The correct answer's: the document contradicts it | 12 | 12 | 12 |
| Neither: the document supports both | 58 | 72 | 80 |

- **Model mistakes are few and bunched.** Apart from Gemini's one broken answer, the models get
  38, 41 and 39 fields wrong. Most sit in a few documents: a chart's ten business units left out
  of its revenue list (Gemini and `gpt-5.6-terra`, 20 fields each); the wrong row of a shipping
  table taken as the latest shipment (`gpt-5.6-luna`, 19 fields); a row label the schema has no
  field for, added anyway (11 each). The rest are one to four fields each: a care-of company named
  as the transfer agent, a cheque's routing and check numbers swapped, a tick box misread, an ID
  with its last character dropped.
- **Some correct answers are wrong.** One schema asks for `migration_option` while its correct
  answer uses `migration_options`; all three models follow the schema and lose 10 fields. One
  receipt reads `INDUNA` and its correct answer says `INDINIA`.
- **Many "errors" are a reading the document allows.** A glossary that repeats a letter heading
  after a page break is one section in the correct answer and two in the models' (43 to 49
  fields). A heading "Pay-In Sheet - 2025-09" is copied whole where the correct answer drops the
  date. A city is given with its state where the schema has no state field.
- **Input formatting leaks into answers.** The input text is Markdown, which writes `*` as `\*`.
  `gpt-5.6-luna` copied the backslash into 48 fields, `gpt-5.6-terra` into 16, Gemini into none.

So the three large models are close on real mistakes as well as on score, and their score gaps
are smaller than the effect of the empty-field convention.

**The small models fail differently.** Their losses are mostly real values. Of Qwen's 25 answers
that are not valid JSON, 17 break only in their last one or two characters, and each parses once
that is fixed. A sample of their other errors (eight per type and model, not a full reading) shows
long tables drifting out of line, routing and check numbers swapped, and NuExtract scaling numbers
(28,609 written as 28,609,000,000 and 0.08 as 8).

## One sentence in the prompt

Three current models were run on 4 and 5 Oct 2026 with the original prompt (v1) and with v2, which
adds one sentence to the system prompt:

> Include every field the schema defines; when the document gives no value for a field, write null.

Same 300 documents, same scorer, reasoning level medium throughout. Intervals are paired bootstrap
([`scripts/bootstrap.py`](../scripts/bootstrap.py)); higher is better:

| Model | Official, v1 | Official, v2 | v2 minus v1, 95% interval | Counted, v1 | Counted, v2 |
|---|---|---|---|---|---|
| `gpt-6.1-sol` | 0.9407 | 0.9910 | +0.0503 [+0.0374, +0.0642] | 0.9374 | 0.9877 |
| Gemini 3.8 Flash | 0.9441 | 0.9886 | +0.0445 [+0.0310, +0.0584] | 0.9408 | 0.9853 |
| `gpt-6-luna` | 0.9364 | 0.9580 | +0.0217 [+0.0094, +0.0336] | 0.9330 | 0.9547 |

For Sol and Gemini the sentence is worth about five points, as the error analysis predicted.
`gpt-6-luna` gains about two.

## The same fix by code

[`scripts/null_fill.py`](../scripts/null_fill.py) takes each stored answer and adds, as `null`,
every field its schema defines that the answer leaves out. A second variant also turns `""` into
`null`. It reads only the schema and the model's answer, never the correct answer. Official score,
higher is better:

| Answers | As answered | Missing fields → `null` | And `""` → `null` |
|---|---|---|---|
| `gpt-6.1-sol`, v1 | 0.9407 | 0.9863 | 0.9886 |
| Gemini 3.8 Flash, v1 | 0.9441 | 0.9886 | 0.9907 |
| `gpt-6-luna`, v1 | 0.9364 | 0.9813 | 0.9834 |
| `gpt-6-luna`, v2 | 0.9580 | 0.9805 | 0.9805 |
| Gemini 3.8 Flash, 18 Sep | 0.9446 | 0.9852 | 0.9874 |
| `gpt-5.6-terra`, 18 Sep | 0.9380 | 0.9820 | 0.9854 |
| `gpt-5.6-luna`, 18 Sep | 0.9372 | 0.9788 | 0.9829 |

- **For Sol and Gemini, the code and the sentence do the same job.** v2 minus filled v1 is
  +0.0025 [−0.0015, +0.0070] for Sol and −0.0021 [−0.0072, +0.0028] for Gemini, and their v2
  answers leave out no schema field.
- **`gpt-6-luna` did not follow the sentence.** Its v2 answers still leave out 2,156 schema
  fields, and filled v1 beats v2 by 0.0254 [0.0135, 0.0384]. Where a model does not reliably follow
  a formatting instruction, the code is the dependable fix: it costs nothing and needs no new run.
- **The 18 Sep order holds.** Filled, the three API models score 0.987, 0.985 and 0.983.
- **The small models gain little.** Qwen moves from 0.818 to 0.825, since its 25 broken answers
  cannot be filled. NuExtract does not move: its template already writes all but one of the fields.

## Which answers should a person read?

A cheap answer is only useful if the doubtful ones can be found without reading everything.
[`scripts/review_routing.py`](../scripts/review_routing.py) tests three signals on stored answers,
with no new model run. The answer is `gpt-5.6-luna`'s from 18 Sep, null-filled by code as above.
Each signal is computed without the correct answer:

- **Disagreement:** the share of fields where Gemini 3.8 Flash's answer, filled the same way,
  differs.
- **Not in the text:** the share of filled-in values that cannot be found in the document's text,
  after lower-casing and removing spaces. Values the schema lists as allowed are skipped.
- **Left out:** the share of fields the code fill had to add.

The rules were fixed before any score was looked at, so all 300 documents are used. Fewer
documents sent, a lower error among those passed and more mistakes sent are better. 95% intervals
resample whole documents:

| Send the document to a person when | Documents sent | Counted error among those passed | Model's own mistakes sent, of 39 fields |
|---|---|---|---|
| Never | 0% | 2.67% [1.46%, 4.08%] | 0 |
| The two models disagree on any field | 14% [10%, 18%] | 2.62% [1.17%, 4.28%] | 30 (77%) [31%, 100%] |
| Any value is not in the text | 14% [10%, 18%] | 3.35% [1.86%, 5.03%] | 0 |
| Any field was left out | 19% [15%, 24%] | 4.01% [2.17%, 5.95%] | 2 (5%) [0%, 25%] |
| Any of the three | 34% [29%, 40%] | 3.54% [1.52%, 5.66%] | 30 (77%) [31%, 100%] |

- **A second model is the signal that works.** Disagreement sends one document in seven and
  catches 30 of the 39 mistake fields, the wrong shipping row (19 fields) among them. It misses
  three documents where Gemini made the same mistake: the row label the schema has no field for
  (two documents, 7 fields) and two calorie values left out of a table.
- **"Not in the text" catches none.** Each of the model's mistakes is real text from the document,
  put in the wrong field or left out. This check finds invented values, and this model invented
  none.
- **Review does not lower the counted error.** Most of what the counted score still charges is
  answer-key errors and readings the document allows. Both models share them, so no signal taken
  from the answers can find them.
- **Thresholds fitted on half the documents did not work.** The plan was to choose thresholds on
  one seeded half and test them on the other. The first half holds only 7 mistake fields, and the
  document with 3 of them has every signal at zero, so every fitted rule sent all documents. The
  script prints that result too.
- **39 fields in 12 documents is a small base**, hence the wide intervals in the last column.

## How the last-pass runs were made

They did not all go through the paid API. Each answer records its route (`answers_by_route` in a
run's JSON where a run mixes them):

- **OpenAI** ran through the `pi` command-line client with its tools, context files and system
  prompt switched off and this project's prompt in their place. Its `openai/` provider bills the
  API, so most OpenAI answers are API answers. Its `openai-codex/` provider uses a ChatGPT Plus
  plan, which takes no temperature and may add a fixed preamble of its own; 136 of Sol's 300 v1
  answers and 1 of Luna's came that way.
- **Gemini** ran through Google's Antigravity command-line client on a free sign-in, with a custom
  agent that drops the client's own prompt and tools. A tool call would have made that answer an
  error; none occurred.

Before a route was trusted, a stored model was re-run through it and compared with its 18 Sep API
run, document by document ([`scripts/calibrate.py`](../scripts/calibrate.py), re-run minus stored
run):

| Re-run | Official gap, 95% interval | Counted gap, 95% interval | Documents scored the same |
|---|---|---|---|
| `gpt-5.6-luna`, API again | +0.0013 [−0.0061, +0.0103] | −0.0000 [−0.0099, +0.0097] | 276 of 300 |
| `gpt-5.6-luna`, ChatGPT Plus | +0.0027 [−0.0017, +0.0102] | +0.0027 [−0.0017, +0.0103] | 276 of 300 |
| Gemini 3.8 Flash, Antigravity | −0.0005 [−0.0066, +0.0051] | +0.0028 [−0.0046, +0.0109] | 264 of 300 |

Every interval contains zero, so the route makes no measurable difference here. Gemini's
Antigravity re-run is also its v1 run above. The API re-run measures run-to-run noise: 24
of the 300 documents change score between two API runs of the same model and prompt
([`scripts/power.py`](../scripts/power.py) sets that noise beside the gaps between models).

There is no euro column for the last pass, since it mixed API billing with plan allowances, and
seconds per document are not comparable either: the command-line clients add start-up time.
