# Local Langfuse callback check

These are **in-memory SDK measurements**, not Cloud traces. The two runs used
the real local Qwen3 4B, 8192 context, both stdio servers and local v2 prompt
text. Each trace had two reads, one scoring call and one save. No raw
documents, local paths or keys are included here.

| Pair | Stage | Wall seconds | Input tokens | Output tokens |
| --- | --- | ---: | ---: | ---: |
| 01 | extract_skills | 34.888 | 153 | 216 |
| 01 | score_gap | 0.027 | 0 | 0 |
| 01 | generate_questions | 3.166 | 112 | 86 |
| 02 | extract_skills | 4.700 | 141 | 133 |
| 02 | score_gap | 0.012 | 0 | 0 |
| 02 | generate_questions | 1.797 | 123 | 45 |

Times include model loading and scheduling. A prior run had a large clock
gap and duplicate wrapper/inner read observations. The timings above come
from the subsequent run after disabling callbacks on the inner path-based
read. Scoring uses no LLM. Missing model usage would be recorded as null.

## Observed Phase 4 failures

No Cloud traces existed for these original runs. Do not treat these notes as
before/after trace evidence. The original and corrected text is in src/prompts.py.

- Extraction v1, pair 01 altered Tableau in a quote. Pair 02 combined
  noncontiguous fragments into "The role requires SQL". Both failed verbatim
  validation. V2 requests the shortest literal evidence and validates whole
  skill names against the source. Both pairs passed on rerun.
- Questions v1 with extraction v2, pair 01 copied the Docker example into
  Azure and NLP questions. Validation stopped the save. Questions v2 supplies
  that hint only when Docker is missing. The rerun targeted Azure and NLP.

For later controlled comparisons, select the revision of only the affected
prompt and hold the other one fixed. Preserve IDs for every new run, including
failed runs. Historical failures may not reproduce exactly.
