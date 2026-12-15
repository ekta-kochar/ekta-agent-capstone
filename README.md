# SkillAlign AI

**Sabudh GenAI mini-project · Agent Track, Project 5**

Resume vs. Job Description Skill Gap and Interview Preparation Agent

**Demo video** · Pending upload

A job seeker needs to know which skills a CV demonstrates, where the evidence is missing and what to practise before an interview. SkillAlign AI compares explicit technical skills, shows the supporting text and generates three interview questions with suggested answer points. It runs locally and exports PDF and JSON preparation sheets.

**Example** · The [sample CV](data/samples/resumes/resume_02.txt) mentions Python, SQL and Excel. The [job description](data/samples/job_descriptions/jd_02.txt) asks for Python, SQL and Docker. Python and SQL match, giving **2/3 = 66.67%**. Excel carries no penalty. The interview guide asks how to package a Python script in Docker.

## Architecture

```mermaid
flowchart TD
    A["Approved sample IDs"] --> F["Filesystem MCP · read_text_file"]
    F --> X
    B["Private CV and pasted JD · local memory"] --> X
    subgraph G["LangGraph · recursion limit 6"]
        X["1. extract_skills"] --> S["2. score_gap"]
        S --> Q["3. generate_questions"]
    end
    X -.-> L["Ollama · Qwen3 4B"]
    Q -.-> L
    S -.-> C["FastMCP · compute_skill_overlap"]
    Q --> P["FastMCP · save_prep_sheet"]
    P --> R["Streamlit downloads or CLI JSON"]
    G -.-> T["Langfuse · opt-in for approved samples"]
```

1. **Extract skills.** LangChain calls Qwen3 4B on paired text sections. Pydantic checks the response structure. Python verifies the quoted evidence and skill boundaries against each source. Unsupported evidence stops scoring.
2. **Score the gap.** The local tool trims, case-folds, maps [documented aliases](src/agent/scoring.py) and deduplicates labels. Coverage is 100 × matched unique JD skills ÷ all unique JD skills, rounded once to two decimals. C, C++ and C# remain distinct. An empty JD skill set yields no percentage. If the JD contains skills but the CV extraction is empty, the app withholds the score. Verified skill sets with no overlap still score 0%.
3. **Generate questions.** One batch assigns beginner, intermediate and advanced questions across up to three missing skills in extraction order. Full coverage targets demonstrated skills. Invalid items produce a warning. An unscorable JD prompts a request for clearer input.

### Technology and boundaries

| Component | Responsibility |
|---|---|
| Python 3.11, LangGraph, Pydantic | Typed shared state, fixed execution order and validated tool inputs |
| LangChain, Ollama | Structured local inference with thinking disabled and an 8,192-token context |
| langchain-mcp-adapters | Opens two stdio servers and exposes three tools |
| Official Filesystem MCP | Read-only access under the sample directory, restricted by the [manifest](data/manifest.json) |
| Python FastMCP | Deterministic overlap and validated report creation |
| Streamlit, pypdf, defusedxml, ReportLab | CV input, previews and report downloads |
| Langfuse Cloud | Versioned prompts, masked traces, dataset experiments and numeric scores |

## Run locally

Tested on Apple Silicon macOS with Python 3.11.9, Node.js 26.3.0, npm 11.16.0 and Ollama 0.40.22. Use a shell with Git, Python 3.11, Node.js, npm and npx available. After cloning, run commands from the repository root.

### 1. Install the locked dependencies

```bash
git clone https://github.com/ekta-kochar/ekta-agent-capstone.git
cd ekta-agent-capstone
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pip check
npm ci --ignore-scripts
npm ls --depth=0
cp -n .env.example .env
```

If you already have the checkout containing this README, skip the first two commands. The Python dependencies include FastMCP. npm installs the official filesystem server locally. The agent starts and closes both servers automatically. No separate MCP service or Docker setup is required.

### 2. Start Ollama and download the model

If Ollama is installed, start the app or run `ollama serve` in a separate terminal. Use only one server on port 11434. In the project terminal run:

```bash
ollama pull qwen3:4b
ollama list
```

<details>
<summary>Alternative for macOS · verified project-local Ollama archive</summary>

With no other Ollama server running, use the following commands from the project root.

```bash
mkdir -p .ollama/runtime
curl -fsSL --retry 2 https://github.com/ollama/ollama/releases/download/v0.40.22/ollama-darwin.tgz -o .ollama/runtime.tgz
echo '52d17a0e4611b998c30aab437361a93503e0a9d0c9dc89e8f7eec21794aaa042  .ollama/runtime.tgz' | shasum -a 256 -c - && tar -xzf .ollama/runtime.tgz -C .ollama/runtime
OLLAMA_MODELS="$PWD/.ollama/models" OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NO_CLOUD=1 .ollama/runtime/ollama serve
```

Keep that terminal open. In another terminal at the project root run `.ollama/runtime/ollama pull qwen3:4b`. The verified local model ID was `359d7dd4bcda`. Model tags can change.

</details>

### 3. Launch SkillAlign AI

```bash
.venv/bin/python -m streamlit run streamlit_app.py
```

Open the local URL printed by Streamlit. Choose **Try a Demo**, select `resume_02` and `jd_02`, then click **Analyse Skills**. Inspect the evidence and download either report. The CLI runs the same sample without a browser.

```bash
.venv/bin/python -m src.app --resume resume_02 --jd jd_02
```

**Privacy.** In **Analyse My CV**, upload a text PDF, DOCX or UTF-8 TXT file, or paste the CV. Paste the JD and check both previews. This mode fixes inference to loopback Qwen3, disables tracing and builds the report in memory. Clear personal data after use. Downloads can contain personal text. Approved samples instead save JSON under ignored `outputs/`. Never put personal files in `data/samples/`.

### 4. Configure Langfuse for public samples and evaluation

Local analysis needs no Cloud account. For tracing, create a Langfuse Cloud project and a project key pair. Set `LANGFUSE_HOST` to the regional project host and enter `LANGFUSE_PUBLIC_KEY` and `LANGFUSE_SECRET_KEY` in the ignored `.env`. Keep keys out of Git. See [.env.example](.env.example).

The demo reads exported `OLLAMA_MODEL` and `OLLAMA_BASE_URL` overrides from the shell. Both modes set `num_ctx=8192` in code. The template documents this fixed value. The Langfuse client reads its settings directly from `.env`.

Enable **Langfuse Cloud tracing** in demo mode or append `--trace` to the CLI command. The client synchronises missing prompt revisions and rejects drift. The submission uses extraction v3 and questions v5. To run two traced examples and verify session, tags, stage order, masked tool inputs and outputs, latency and tokens:

```bash
.venv/bin/python -m scripts.verify_traces
```

## Tests and evaluation

```bash
# Offline suite with local MCP servers
.venv/bin/python -m pytest -q
# Include the five Ollama integration tests
SKILLALIGN_LIVE=1 .venv/bin/python -m pytest -q
# Start a new Langfuse Dataset experiment
.venv/bin/python -m eval.run_eval
```

[Evaluation instructions](eval/README.md) explain Cloud readback and metric definitions. The runner verifies the frozen files and Cloud labels before inference. Review generated trace URLs for project identifiers before sharing.

### Verified results · 15 December 2026

The [15 cases](eval/dataset.json) are **small, simplified and reused**. They include one Kaggle-derived teaching pair, a synthetic scoring control and 13 further synthetic cases. Reference labels were written independently of the scorer, without a second annotator. The same cases informed prompt fixes. These results cannot estimate accuracy on unseen CVs.

| Measure | Verified result |
|---|---:|
| Micro precision / recall / F1 | 100% / 100% / 100% across 56 reference labels |
| Exact coverage | 12/12 scorable cases |
| Expected unscorable or blank status | 3/3 |
| Matched sets, missing sets and counts | 13/13 each |
| Valid preparation sheets | 13/13 eligible, 13/15 overall |
| Automated question targeting | 12/12 cases, 36 questions |
| Cloud experiment links and numerical scores | 15/15 links, 219 scores verified |
| Median elapsed time / total tokens | 11.146 seconds / 7,971 tokens |

[Verification report](eval/submission-verification.md) · [Per-case results](eval/runs/experiment-20261215-124820-2e4a7.json) · [Sanitised trace evidence](docs/langfuse_traces/experiment-20261215-124820-2e4a7.json)

![Extraction metrics and workflow pass counts](eval/plots/experiment-20261215-124820-2e4a7/quality.png)

![Seconds and tokens for each of the 15 cases](eval/plots/experiment-20261215-124820-2e4a7/runtime.png)

### Failure and correction

In [E04](eval/failure_case.md), a CV listed Excel and Tableau while the JD required Python. The 0% score was correct, but the model copied incomplete question openings from prompt v3. Pydantic rejected the sheet. Prompt v4 removed those fragments and supplied a complete example. The same case then passed. The current v5 batch also passed with three Python questions. Historical and current question-count rules differ.

A separate [manual acceptance test](eval/failure_case.md#manual-acceptance-case) exposed an invented colon in the JD quote `machine: learning`. Scoring stopped despite a correct skill label. The correction recovers a unique source span and revalidates it. Both CV variants then scored 3/5 (60%). This example was kept outside the frozen 15 cases.

### Reproducibility check

A fresh local clone of `a0e8ca7` installed the locked dependencies and passed `pip check`. The offline suite passed 103 tests and skipped five live tests. Streamlit responded to its health check. The CLI reproduced 66.67% coverage and three Docker questions using the existing local Ollama service. These [initial checks](eval/verification-before-jd-fix.md) preceded the quotation correction. The Langfuse results above include the quotation fix and precede the empty-CV-extraction safeguard. All 111 offline tests passed, including [both pasted CV regression cases](tests/test_interface.py). Five live tests were skipped.

## Repository guide

| Path | Contents |
|---|---|
| [data/](data/) | [Provenance and licences](data/README.md), manifest, samples and [example query](data/sample_queries.json) |
| [src/agent/](src/agent/) | [Graph](src/agent/graph.py), [MCP client](src/agent/mcp_client.py), [FastMCP tools](src/agent/mcp_server.py), validation and scoring |
| [src/](src/) | [CLI](src/app.py), [configuration](src/config.py), [prompts](src/prompts.py), parsing and PDF export |
| [streamlit_app.py](streamlit_app.py) | Interactive interface |
| [eval/](eval/) | Frozen inputs, [experiment runner](eval/run_eval.py), metrics, plots and failure analysis |
| [docs/langfuse_traces/](docs/langfuse_traces/) | Sanitised evidence and historical checks |
| [tests/](tests/) and [scripts/](scripts/) | Regression tests and verification utilities |

## Limitations and future work

Coverage measures explicit skill mentions. It cannot establish proficiency, weigh preferred qualifications or resolve alternative requirements. A missing match means the skill was not evidenced in the extracted CV text. Scanned PDFs need OCR before upload. Long documents require additional extraction calls. Automated question checks cannot establish answer quality.

A future evaluation should use unseen full-length documents, independently reviewed labels and human ratings of interview questions.
