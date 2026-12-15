# SkillAlign AI · Submission verification

15 December 2026 · Agent Track, Project 5 · a0e8ca7 plus the local JD quotation correction

[Run and numerical scores](runs/experiment-20261215-124820-2e4a7.json) · [Cloud readback](../docs/langfuse_traces/experiment-20261215-124820-2e4a7.json) · [Frozen labels](dataset.json)

The [previous verification](verification-before-jd-fix.md) records the initial live suite. After the [manual acceptance failure](failure_case.md#manual-acceptance-case), both local CVs scored 60% and all six focused regression checks passed. This case sits outside the frozen dataset. At that point 109 offline tests passed. The later empty-extraction safeguard was verified separately with the pasted CV and an offline replay. The final offline suite passed 111 tests with five live tests skipped. The experiment below predates that safeguard.

## Official Langfuse Dataset experiment

All 15 inputs and expected outputs matched the frozen data. Each case ran once. Langfuse authentication and managed prompt text checks passed. All 15 trace IDs matched experiment items after ingestion. All 219 numerical scores matched the saved values. Session IDs, both tags and usage totals were checked for every case. The first Cloud readback showed 14 experiment items. A second lookup confirmed all 15 without rerunning inference.

| Automated check | Result |
|---|---:|
| Micro precision, recall and F1 | 100% each, 56 TP, 0 FP, 0 FN |
| Exact numerical coverage | 12/12 |
| Correct unscorable or blank status | 3/3 |
| Matched set, missing set and counts | 13/13 each |
| Valid sheets | 13/13 eligible, 13/15 overall |
| Question targeting | 12/12, 36 questions |
| Expected completion | 15/15 |

All 12 scorable traces showed ordered extraction, scoring and question generation. Each had two restricted reads, one overlap call and one sheet save with masked arguments and results. E10 had no explicit JD skills and skipped question inference. E11 and E12 stopped during extraction as expected. Total case time was 154.042 seconds, median 11.146 seconds, with 7,971 tokens. This excludes Cloud verification time.

![Pass counts](plots/experiment-20261215-124820-2e4a7/quality.png)

![Case latency and tokens](plots/experiment-20261215-124820-2e4a7/runtime.png)

## E04 regression

[Historical failure and correction](failure_case.md) used extraction v2 and questions v3 then v4. Cloud readback confirmed the overlap stayed correct while schema validity and question targeting each improved from 0 to 1. The current extraction v3 and questions v5 use a different three-question batch. E04 scored 0% as expected and passed both checks. Its three Python questions covered lists versus tuples, recursive factorial and debugging a recursion error. Extraction used 238 tokens in 2.715 seconds, scoring used zero in 0.007 seconds and generation used 368 in 7.804 seconds.

These short examples were reused during development. Automated targeting checks labels, mentions and counts. It cannot establish answer accuracy or performance on unseen CVs. Historical targeting used different per-skill counts.
