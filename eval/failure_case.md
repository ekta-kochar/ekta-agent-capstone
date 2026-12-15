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
