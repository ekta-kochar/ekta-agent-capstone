# SkillAlign evaluation

[Submission results](submission-verification.md) · [Historical comparison](summary.md) · [Failure analysis](failure_case.md)

## Reproduce the submission evaluation

Complete the [local setup and Langfuse configuration](../README.md) first.
Run from the repository root with Ollama active. The first command checks
the frozen inputs offline. The second creates a new Cloud experiment and
prints its run name.

```bash
.venv/bin/python -m pytest -q tests/test_evaluation.py
.venv/bin/python -m eval.run_eval
```

After Cloud ingestion, paste the **new** run name when prompted, without
the directory or file extension. The verifier checks all experiment links
and numeric values against the local run.

```bash
printf 'New experiment name: '
read -r RUN
.venv/bin/python -m eval.verify "eval/runs/${RUN}.json"
```

If ingestion is incomplete, repeat only verification. The verifier writes
to `docs/langfuse_traces/` using the run name. Redact project identifiers
before sharing. Avoid using archived names, which would overwrite existing
evidence. The historical `eval.report` utility writes to fixed plot paths
and uses the older comparison layout. The submission plots are stored in
their own [run directory](plots/experiment-20261215-124820-2e4a7/).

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
