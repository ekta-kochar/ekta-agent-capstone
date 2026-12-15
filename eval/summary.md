# SkillAlign AI · 15-case evaluation

**Three failed preparation sheets were recovered without changing scoring.**
The initial run loaded the labels and inputs from Langfuse Datasets. Its
legacy run links were unavailable in the Experiments API. All 15 original
traces and 219 numeric score values were verified separately. The corrected
SDK experiment has 15 verified item-to-trace links and 219 verified scores.

![Before and after pass counts](plots/quality.png)

| Automated metric | Baseline | Corrected |
|---|---:|---:|
| Extraction micro precision / recall / F1 | 100% / 100% / 100% | 100% / 100% / 100% |
| Exact percentage on scorable pairs | 12/12 | 12/12 |
| Correct unscorable or empty status | 3/3 | 3/3 |
| Matched / missing / counts correct | 13/13 each | 13/13 each |
| Pydantic-valid sheets, all attempts | 10/15 | 13/15 |
| Valid sheets, non-blank pairs | 10/13 | 13/13 |
| Question targeting, eligible pairs | 9/12 | 12/12 |
| Expected completion including two rejections | 12/15 | 15/15 |

Both runs had 56 true positives, zero false positives and zero false negatives.
E10 had no requirements and returned null coverage. E11 and E12 were
rejected before inference. E04, E07 and E08 failed question validation
in the baseline, despite correct extraction and scoring. All three passed
on rerun. [Failure analysis and trace comparison](failure_case.md)

## Qualitative review

The assistant reviewed the wording of all 35 corrected questions. This was
a qualitative inspection without a separate human assessor. No human scores
were logged. E04 now progresses from a Python definition to implementation
and debugging. E02, E06, E09 and E13 repeat the same Docker questions despite
different contexts. E15's introductory NLP wording is awkward. Topic matching
does not establish personalisation, factual accuracy or interview quality.
No independent expert verified answer points.

## Runtime

![Per-case latency and token counts](plots/runtime.png)

The initial run took 180.805 s in aggregate (12.842 s median) and used 7,414
tokens. The rerun took 210.448 s (14.030 s mean, 13.989 s median) and used
7,876 tokens. This includes 462 more tokens and nine additional questions.
Each run used local Qwen3 4B, 8,192 context and temperature zero. They ran
in different orders. Single-run wall times do not isolate prompt overhead.

Only two examples were existing controls. The 13 new pairs are short,
synthetic and labelled independently of the scorer. The rerun reused the
same cases after debugging. These numbers do not establish performance
on unseen, long, private or multilingual CVs.

[Methods](README.md) · [Frozen labels](dataset.json) ·
[Baseline traces](../docs/langfuse_traces/benchmark-20261214-103830-0ce96.json) ·
[Corrected traces](../docs/langfuse_traces/experiment-20261214-104327-61912.json)
