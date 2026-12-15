# SkillAlign evaluation

Run from the project root after the Python, Node, Ollama and Langfuse Cloud
setup in the [README](../README.md). These commands use the configured project
and create a new experiment. They do not replace historical measurements.

```bash
.venv/bin/python -m pytest -q tests/test_evaluation.py
.venv/bin/python -m eval.run_eval
# Substitute the experiment filename printed by the runner.
.venv/bin/python -m eval.verify eval/runs/experiment-20261214-104327-61912.json
.venv/bin/python -m eval.report eval/runs/benchmark-20261214-103830-0ce96.json eval/runs/experiment-20261214-104327-61912.json
```

The runner prints a run name. The checkpoint is eval/runs/ followed by that
name and .json. Wait for Cloud ingestion before verification. The report
command reproduces the included figures using Arial or DejaVu Sans.

## Design and labels

- Each record in dataset.json has manually specified skills, matched and
  missing lists, counts, percentage and expected status. Labels were written
  independently of the production scorer, without a second human annotator.
  The scoring-only test passes the fixed lists to the production function.
  The experiment instead supplies only document IDs to the graph. No answers
  are included in model prompts. Hash checks cover labels, manifest and input
  bytes. The cloud copy must match the local key before execution.
- Count explicit, affirmative technical skills. Ignore headings, instructions
  and negated experience. Do not infer proficiency. Retain source spelling for
  extraction. For overlap, expected matches include the specified aliases.
  E11 and E12 have placeholder empty sets and zero counts because their
  expected outcome is rejection, not a scored sheet.
- The 15 pairs include two development controls and 13 new synthetic pairs
  at baseline. The same 15 were rerun after inspecting failures. This is a
  regression benchmark, not an independent estimate of future accuracy.
- Only approved sample IDs, label data and masked workflow telemetry go to
  Langfuse. Local checkpoints include the generated questions and answer points
  from these public inputs. Trace links require project access.

## Automated metrics

- Compare sets of (case, document side, trimmed case-folded label). Deduplicate
  within a side. No alias credit at extraction. A label on the wrong document
  creates both a false positive and a false negative. Sum TP, FP and FN across
  13 non-blank pairs. Precision = TP/(TP+FP), recall = TP/(TP+FN), and
  F1 = 2TP/(2TP+FP+FN). Empty predictions contribute every missed label.
- Exact coverage/status over 15 requires the expected status and exact
  two-decimal percentage, or the specified empty-input rejection. E10 must
  return unscorable and null. Matched, missing and count checks each use
  all 13 non-blank pairs. A later generation failure preserves earned scoring
  credit but fails sheet and question checks.
- Schema validity requires successful graph validation and revalidation of
  the saved preparation request plus agreement with the graph's score.
  Rejections receive zero for sheet validity. Report both all attempts and
  13 sheet-eligible pairs. Completion accepts the two expected rejections.
- Historical targeting required three questions per missing skill or one
  per demonstrated skill at full coverage. The simplified workflow checks
  three questions total, covering up to three distinct eligible skills with
  literal mentions. The 12 scorable cases include failures. This automated
  check cannot establish technical correctness. Compare the two definitions
  separately. The historical results and frozen labels remain unchanged.
- Wall time includes MCP startup and validation through reading the saved
  sheet. It excludes dataset provisioning, score submission and plotting.
  Ollama counts include prompt and response tokens across all calls.
  Empty-file rejection uses zero tokens. Unknown usage is null and is not
  published as a zero. The experiment is sequential, without repeated timing
  trials. Different order, load and caching can change latency.
