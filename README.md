# ekta-agent-capstone
An AI-powered resume and job description skill gap analyser and interview preparation agent using LangGraph, MCP, Ollama and Langfuse.

## SkillAlign AI · Local setup

Sabudh GenAI, Agent Track, Project 5. This setup checks local inference on a
synthetic resume and JD. Skill scoring runs offline. The agent workflow and tracing are planned.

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
the check and press Ctrl+C afterwards. Only use one server on port 11434.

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

## Phase 2 · Skill coverage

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

## Phase 3 · MCP integration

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
