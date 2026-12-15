# SkillAlign AI
An AI-powered resume and job description skill gap analyser and interview preparation agent using LangGraph, MCP, Ollama and Langfuse.

## Application interface

After setup, start the local Ollama server as described below. From the
repository root in a second terminal, run one of these commands:

```bash
.venv/bin/python -m streamlit run streamlit_app.py
.venv/bin/python -m src.app --resume resume_02 --jd jd_02
```

Open [the dashboard](http://127.0.0.1:8501). **Analyse My CV** is the
default. Upload a text PDF, DOCX or UTF-8 TXT file, or paste the CV. Paste
the full job description. The optional company and job title appear on the
downloads and do not influence scoring. Expand the previews to check the
extracted text before clicking **Analyse Skills**.

Personal mode is for this local machine. Run with the supplied loopback-only
Streamlit configuration and local Ollama command. There is no Langfuse option
in this mode. The model endpoint is fixed to local Qwen3 4B. The graph
extracts named skills from both documents, checks evidence locally
and uses the MCP scorer and in-memory sheet response. It never adds
uploads to the sample folder. The application keeps personal input and
results in session memory. Choose **Clear personal data** after reviewing.
This resets the interface, not browser downloads or OS memory caches.
PDF and JSON downloads can contain personal evidence. Store them securely.

Uploads are limited to 5 MB, 30 PDF pages, 25 MiB unpacked DOCX and 60,000
characters per document. Oversized or unreadable inputs produce errors.
Use text-based documents. Images, complex layout and columns may lose
information or change reading order. A page without extractable text
requires OCR or a manual paste. Inspect the preview for mixed image/text
pages. Long documents take additional model calls.

**Try a Demo** uses only approved samples. Demo and CLI analyses save a
sheet under ignored outputs/. Switching documents clears stale results.
Demo tracing is off by default. Enable the Langfuse toggle or CLI --trace option
to sync prompts and send masked traces. Elapsed time includes workflow setup
and any tracing overhead. Tokens are the sum of Ollama input and output usage
across generations, or unavailable if incomplete.

Run the interface checks with Ollama active:

```bash
SKILLALIGN_LIVE=1 .venv/bin/python -m pytest -q tests/test_interface.py tests/test_documents.py
```

## SkillAlign AI · Local setup

Sabudh GenAI, Agent Track, Project 5. This setup checks local inference on a
synthetic resume and JD. Skill scoring runs offline. The three-node workflow uses local Ollama and MCP.

### Python on Apple Silicon

Run from the repository root with native Python 3.11.9. The pinned versions
in requirements.txt include transitive dependencies. requirements.in lists
the direct dependencies, including the MCP SDK's FastMCP implementation.

```bash
python3 --version
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
```

### Local Ollama on macOS

For a fresh checkout, download and verify the standalone macOS build once.
Skip this block when the project runtime is already present.

```bash
mkdir -p .ollama/runtime && \
  curl -fsSL --retry 2 https://github.com/ollama/ollama/releases/download/v0.40.22/ollama-darwin.tgz -o .ollama/runtime.tgz && \
  echo '52d17a0e4611b998c30aab437361a93503e0a9d0c9dc89e8f7eec21794aaa042  .ollama/runtime.tgz' | shasum -a 256 -c - && \
  tar -xzf .ollama/runtime.tgz -C .ollama/runtime && \
  ls .ollama/runtime && \
  file .ollama/runtime/ollama
```

In one terminal, start the local server. Keep this terminal open during
the demonstration and press Ctrl+C afterwards. Only use one server on port 11434.

```bash
OLLAMA_MODELS="$PWD/.ollama/models" OLLAMA_HOST=127.0.0.1:11434 OLLAMA_CONTEXT_LENGTH=8192 OLLAMA_NO_CLOUD=1 .ollama/runtime/ollama serve
```

In another terminal at the repository root, pull the model once and run the check.

```bash
.ollama/runtime/ollama pull qwen3:4b
.venv/bin/python scripts/check_ollama.py
.ollama/runtime/ollama ps
```

The test requests 8,192 context tokens and disables thinking. It compares
two runs against hand-written skill sets and checks evidence against each
source. The first run includes loading time if the model was unloaded.
The model tag can change upstream. Use the model ID from
`.ollama/runtime/ollama list` to compare installations.

No credentials are needed for this check. For future tracing, copy
`.env.example` to `.env` and use the regional host and keys from your
Langfuse Cloud project. Keep private inputs in data/private/ and generated
reports in outputs/. Only approved public samples belong in data/samples/.

## Skill coverage

[Sample preparation and licences](data/README.md) describe the public teaching
pair. Run the offline tests from the repository root:

```bash
.venv/bin/python -m pytest -q
```

`src/agent/scoring.py` compares extracted labels. Strip surrounding whitespace,
case-fold, expand whole-label aliases (JS → JavaScript, ML → Machine Learning,
NLP → Natural Language Processing, Structured Query Language → SQL), then
deduplicate. Preserve the first trimmed JD spelling and order. Punctuation
matters, including in C++, C# and C. No fuzzy matching or proficiency weighting.

Coverage = 100 × matched unique requirements / unique JD requirements.
Round once to two decimals. Python, SQL and Excel against Python, SQL and
Docker gives 2/3 (66.67%), with Docker missing. Extra skills have no penalty.
No resume skills gives 0% against a nonempty requirement set. No JD skills
gives unscorable with a null percentage. Blank documents and blank labels
fail validation. Evidence checks confirm literal support, not proficiency
or whether a sentence negates a skill.

These tests use hand-labelled skills and do not measure model extraction accuracy.

## MCP integration

Use Node.js with npm and npx (tested on Node 26.3.0). Install the locked
official filesystem package locally once from the repository root:

```bash
npm ci --ignore-scripts
.venv/bin/python -m pytest -q tests/test_mcp_tools.py
```

The tests open real stdio sessions. No model, credentials or background
server is needed. The client uses the installed Node executable directly
and starts FastMCP with the active Python interpreter. Both close when the
`agent_tools()` async context ends.

- `read_text_file` accepts a manifest ID such as `resume_01` or `jd_01`.
  Only this wrapper reaches the agent. The official server runs read-only
  under data/samples/. The wrapper rejects unlisted IDs, symlinks, unsupported
  extensions and blank documents. Treat returned text as untrusted data.
- `compute_skill_overlap` accepts resume_skills and jd_skills lists.
  The hand-labelled public pair scores 3/5 with Azure and NLP missing.
- `save_prep_sheet` accepts a sheet containing the same lists and questions
  with skill and question fields. Use exact JD labels, targeting at least one
  gap when present. With full coverage use a matched skill. With no requirements
  pass an empty question list to save a request for better input.
  The server recomputes the score, creates a unique JSON file exclusively
  in outputs/ and returns its filename. Tests remove their own generated sheet.

## Sequential workflow

Start Ollama as above, install the locked dependencies and run:

```bash
SKILLALIGN_LIVE=1 .venv/bin/python -m pytest -qs tests/test_graph_live.py
```

Each case calls `await run_workflow(resume_id, jd_id)` in src/agent/graph.py.
The three LangGraph nodes run once in order with recursion_limit=6:

1. extract_skills reads approved text through MCP. Qwen3 4B (8192 context,
   temperature 0, thinking disabled) returns labels with verbatim evidence.
2. score_gap calls the deterministic MCP scorer and checks returned counts.
3. generate_questions targets missing skills, or demonstrated skills for full
   coverage. If unscorable, skip generation and request better input.
   The save tool recomputes coverage and writes a unique file under outputs/.

The live tests retain generated sheets. They compare four document skill sets
to hand labels. These short examples do not measure general extraction accuracy.
Literal evidence cannot establish proficiency. Question checks verify target
labels and basic wording, not the technical quality of a question.

## Opt-in Langfuse Cloud tracing

Create a dedicated Langfuse Cloud project. In Project Settings → API Keys,
create a project key pair. Put LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY and
the regional LANGFUSE_HOST from that project in the ignored .env. Start
Ollama as above. Normal tests and unconfigured workflow calls remain offline.

```bash
.venv/bin/python -m scripts.verify_traces
```

This command creates missing versioned prompt labels
for skillalign-extract and skillalign-questions, checks their text against
src/prompts.py and runs the two approved pairs with extraction v3 and questions v5 in a shared session.
It stops on unexpected prompt changes. No production label is required.
A shared Langfuse handler links prompt templates to Ollama generations.
Trace duration is wall time. Token counts are read from child generations.

The SDK mask allows public skill labels, sample IDs, counts and selected
metadata. Document text, raw model responses, evidence, paths and free-form
questions are withheld. Only use the prepared public examples.
After flushing, the script checks Cloud trace details before writing a
metrics summary and authenticated trace URL under docs/langfuse_traces/.
Keep the project private and review summaries before sharing.
[Local checks and historical prompt failures](docs/langfuse_traces/local-check.md)
are separate from Cloud verification.

### Interview preparation downloads

Both modes use one structured question request. Three levels rotate through
the first three missing skill labels in JD extraction order. With full coverage
they target demonstrated skills. A warning identifies incomplete question batches.
PDF and JSON reports include verified CV evidence and answer points.

Coverage measures overlap of explicit technical skill names. It cannot measure
proficiency, interpret qualifications or resolve alternatives. Inspect extracted
evidence for omissions. Long documents use paired sections and can require
additional extraction calls. Failed evidence checks stop scoring.

## Evaluation · 14 December 2026

The corrected Langfuse experiment returned 13 valid preparation sheets and
two expected input rejections. Three initial question-generation failures
were corrected. All 12 scorable pairs passed automated targeting checks.
The 15 short cases include 13 synthetic examples newly written for evaluation.
The same examples were reused after prompt correction.

![SkillAlign evaluation results](eval/plots/quality.png)

[Evaluation command and methods](eval/README.md) ·
[Results and timing plot](eval/summary.md) ·
[Failure, correction and trace links](eval/failure_case.md)

These are historical results from the earlier per-skill question contract.
The current evaluator checks three questions total. No historical metrics
were recomputed.
