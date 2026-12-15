# E04 · Correct score, unusable interview questions

The [resume](../data/samples/resumes/resume_eval_04.txt) names Excel and
Tableau. The [JD](../data/samples/job_descriptions/jd_eval_04.txt) requires
Python. The frozen expectation is no overlap, 0% coverage and three
progressively harder Python questions.

| Measurement | [Before · Langfuse](../docs/langfuse_traces/benchmark-20261214-103830-0ce96.json) | [After · Langfuse](../docs/langfuse_traces/experiment-20261214-104327-61912.json) |
|---|---:|---:|
| Extraction prompt | v2 | v2 |
| Question prompt | v3 | v4 |
| Matched / required | 0/1 | 0/1 |
| Coverage | 0% | 0% |
| Valid saved sheet | 0 | 1 |
| Question targeting | 0 | 1 |
| Wall time | 10.453 s | 17.611 s |
| Tokens | 518 | 637 |

## Diagnosis

The first two stages succeeded. Pydantic rejected the PracticeSet during
generate_questions, so nothing was saved. The masked Cloud trace locates
the failure. A separate local replay with Qwen3 4B revealed the rejected
values. The beginner question was just “What is” and both harder questions
were “How would you”. All three violated the question-mark constraint.

The v3 prompt supplied quoted sentence openings. Without additional hints
the model copied those fragments into the fields. The same pattern occurred
in E07 (JavaScript) and E08 (C#). An intermediate local trial removing
the quoted openings alone produced the placeholder “target skill name” on
Python and C#. That trial is diagnostic only and excluded from benchmark totals.

## Correction and rerun

The generic v4 prompt describes the task without quoted fragments. The
request supplies the complete beginner question and the required term using
the validated gap label. Existing skill-specific guidance remains on v3.
No target labels, validation constraints, graph nodes or scoring rules changed.

On the same pair the rerun produced a Python definition question, a CSV
averaging task and a KeyError debugging scenario with suggested answers.
E07 and E08 also passed. The extra tokens include completing answers that
were previously rejected. The difference between individual timings cannot
be attributed solely to the prompt.

[Regression test](../tests/test_evaluation.py) checks the bad fragment fails
and the new request contract produces a validated three-level sheet through
real MCP tools with a scripted model. The linked trace records document the historical runs. Look up E04 in each file.
The project identifiers in the archived URLs are redacted. See [baseline](runs/benchmark-20261214-103830-0ce96.json)
and [rerun](runs/experiment-20261214-104327-61912.json) for per-case outputs.

## Manual acceptance case

**A colon in the JD quotation blocked scoring.**

This issue surfaced in real-world acceptance testing with a short, controlled
input pair. It is separate from E04 and the 15 frozen evaluation cases. Both
CVs ran through the private local workflow with Qwen3 4B and MCP. Cloud tracing
was disabled for these inputs.

### Reproduction

Original CV

```text
I have experience in Python, SQL and machine learning.
```

Extended CV

```text
I have experience in Python, SQL and machine learning.
I have developed classification and regression models.
```

Identical JD for both runs. Preserve the line break after SQL.

```text
The candidate must have experience in Python, SQL,
machine learning, Docker and AWS.
```

| CV | Before correction | After correction | Validated questions after correction |
|---|---|---|---:|
| Original | 3/5 (60%) | 3/5 (60%) | 3 |
| Extended | Score withheld | 3/5 (60%) | 3 |

With the JD on one line both CVs scored 60% before the fix. The multiline
version reproduced the error. Model outputs can vary across runs.

### Diagnosis

The extended CV yielded five verified labels — Python, SQL, machine learning,
classification and regression. The last two were extra CV skills and did
not affect the denominator. The JD labels were Python, SQL, machine learning,
Docker and AWS. During `extract_skills`, the model returned this JD entry:

```json
{"skill": "machine learning", "evidence": "machine: learning"}
```

The label occurred in the JD. The quote did not, and it did not contain
the intact skill name. [Extraction.check_evidence](../src/agent/schemas.py)
rejected the batch before the scoring tool ran. The application reported
“Skill evidence could not be verified. Score withheld.”

### Correction and safeguards

[extract_documents](../src/agent/graph.py) checks whether removing an
inserted comma, colon or semicolon between words of an absent quotation
recovers the exact bare JD label. Only when the current JD section has a
single eligible whole-term occurrence does it substitute that original
source span. The normal evidence checks still run on both documents.
The scorer and reference labels are unchanged.

The live rerun produced the same malformed quote on the extended case.
Source recovery restored the exact text `machine learning`. Python, SQL
and machine learning matched. Docker and AWS remained missing.

[Regression tests](../tests/test_graph.py) replay both observed responses
and reject absent, negated, ambiguous and partial-word evidence. Run them
without an LLM from the repository root.

```bash
.venv/bin/python -m pytest -q tests/test_graph.py -k 'machine_learning_jd_quote or bad_quote'
```
