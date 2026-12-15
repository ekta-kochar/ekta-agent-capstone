# SkillAlign AI · Submission verification

15 December 2026 · Agent Track, Project 5 · a0e8ca7

[Run and numerical scores](runs/experiment-20261215-114846-af4dc.json) · [Cloud readback](../docs/langfuse_traces/experiment-20261215-114846-af4dc.json) · [Frozen labels](dataset.json)

All five opt-in integration tests and eight focused checks passed in 92.21 seconds. The checks covered filesystem restrictions, FastMCP, the three exposed tools, graph configuration and the E04 regression. Ollama reported qwen3:4b with an active 8,192-token context. The graph recursion limit was six.

## Official Langfuse Dataset experiment

All 15 inputs and expected outputs matched the frozen data. Each case ran once. Langfuse authentication and managed prompt text checks passed. All 15 trace IDs matched experiment items after ingestion. All 219 numerical scores matched the saved values. Session IDs, both tags and usage totals were checked for every case. A shell reporting error obscured the runner exit code after evaluation. Independent Cloud readback confirmed completion.

| Automated check | Result |
|---|---:|
| Micro precision, recall and F1 | 100% each, 56 TP, 0 FP, 0 FN |
| Exact numerical coverage | 12/12 |
| Correct unscorable or blank status | 3/3 |
| Matched set, missing set and counts | 13/13 each |
| Valid sheets | 13/13 eligible, 13/15 overall |
| Question targeting | 12/12, 36 questions |
| Expected completion | 15/15 |

All 12 scorable traces showed ordered extraction, scoring and question generation. Each had two restricted reads, one overlap call and one sheet save with masked arguments and results. E10 had no explicit JD skills and skipped question inference. E11 and E12 stopped during extraction as expected. Total case time was 153.672 seconds, median 11.408 seconds, with 7,971 tokens. This excludes Cloud verification time.

![Pass counts](plots/experiment-20261215-114846-af4dc/quality.png)

![Case latency and tokens](plots/experiment-20261215-114846-af4dc/runtime.png)

## E04 regression

[Historical failure and correction](failure_case.md) used extraction v2 and questions v3 then v4. Cloud readback confirmed the overlap stayed correct while schema validity and question targeting each improved from 0 to 1. The current extraction v3 and questions v5 use a different three-question batch. E04 scored 0% as expected and passed both checks. Its three Python questions covered lists versus tuples, recursive factorial and debugging a recursion error. Extraction used 238 tokens in 2.743 seconds, scoring used zero in 0.007 seconds and generation used 368 in 7.982 seconds.

These short examples were reused during development. Automated targeting checks labels, mentions and counts. It cannot establish answer accuracy or performance on unseen CVs. Historical targeting used different per-skill counts.
