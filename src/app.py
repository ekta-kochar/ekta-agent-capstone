"""Shared execution and command-line interface for approved sample pairs."""
import argparse
import asyncio
import json
from functools import wraps

from src.agent.control import ACTIVE, Control, exclusive
from dataclasses import dataclass
from time import perf_counter

from langchain_core.callbacks import AsyncCallbackHandler

from src.agent.graph import State, WorkflowError, run_workflow, run_private
from src.agent.mcp_client import MANIFEST, agent_tools
from src.agent.mcp_server import OUTPUT
from src.agent.schemas import Documents
from src.config import STAGES, TraceSession, cloud_client, sync_prompts

LABELS = ("Extracting skills", "Calculating coverage", "Preparing interview questions")


def samples():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return {group: {k: v for k, v in files.items() if "_eval_" not in k}
            for group, files in manifest.items()}


async def preview(resume_id, jd_id):
    manifest = samples()
    if resume_id not in manifest["resumes"] or jd_id not in manifest["job_descriptions"]:
        raise WorkflowError("Select an approved resume and job description.")
    async with agent_tools() as tools:
        read = tools["read_text_file"].ainvoke
        return Documents(resume=await read({"document_id": resume_id}),
                         jd=await read({"document_id": jd_id}))


class RunMetrics(AsyncCallbackHandler):
    run_inline = True

    def __init__(self, progress=None):
        self.progress = progress
        self.counts = []
        self.starts = {}
        self.by_stage = {}
        self.truncated = {}
        self.call_starts = {}
        self.usage = {name:[] for name in STAGES}

    async def on_chain_start(self, serialized, inputs, *, name=None, **kwargs):
        if name in STAGES:
            if ACTIVE.get():
                ACTIVE.get().stage = LABELS[STAGES.index(name)]
            self.starts[name] = perf_counter()
            self.by_stage[name] = []
            self.truncated[name] = 0
            self.call_starts[name] = ACTIVE.get().calls if ACTIVE.get() else 0
        if name in STAGES and self.progress:
            index = STAGES.index(name)
            self.progress(index, LABELS[index])

    async def on_llm_end(self, response, **kwargs):
        message = response.generations[0][0].message
        self.counts.append((message.usage_metadata or {}).get("total_tokens"))
        if self.by_stage:
            name = next(reversed(self.by_stage))
            self.by_stage[name].append(self.counts[-1])
            self.usage[name].append(message.usage_metadata or {})
            meta = getattr(message, "response_metadata", {}) or {}
            self.truncated[name] += int(meta.get("done_reason") == "length" or meta.get("done") is False)

    def snapshot(self, control):
        now = perf_counter()
        names = list(self.starts)
        result = {}
        for name in STAGES:
            seen = self.usage[name]
            calls = seconds = 0
            if name in names:
                i = names.index(name)
                following = names[i+1] if i+1 < len(names) else None
                calls = self.call_starts.get(following, control.calls) - self.call_starts[name]
                seconds = round(self.starts.get(following, now)-self.starts[name], 4)
            result[name] = dict(seconds=seconds, calls=calls, retries=control.retries.get(name,0),
                                started=name in names, truncations=self.truncated.get(name,0),
                                usage_complete=len(seen)==calls and all("total_tokens" in u for u in seen),
                                tokens=sum(u.get("total_tokens",0) for u in seen),
                                input_tokens=sum(u.get("input_tokens",0) for u in seen),
                                cached_tokens=sum((u.get("input_token_details") or {}).get("cache_read",0) for u in seen),
                                output_tokens=sum(u.get("output_tokens",0) for u in seen))
        return result

    @property
    def tokens(self):
        if self.counts and None not in self.counts:
            return sum(self.counts)
        return None


@dataclass
class Analysis:
    state: State
    seconds: float
    tokens: int | None
    sheet: bytes


def controlled(fn):
    @wraps(fn)
    async def run(*args, control=None, **kwargs):
        control = control or Control()
        with exclusive(control):
            # Reserve a short cleanup interval for MCP to validate and return partial output.
            async with asyncio.timeout(control.timeout + 5):
                return await fn(*args, **kwargs)
    return run


@controlled
async def analyse(resume_id, jd_id, *, tracing=False, progress=None):
    start = perf_counter()
    metrics = RunMetrics(progress)
    client = trace = None
    if tracing:
        try:
            key, client = cloud_client()
            trace = TraceSession(key, sync_prompts(client))
        except Exception:
            raise WorkflowError("Check Langfuse settings or disable tracing.") from None
    try:
        state = await run_workflow(resume_id, jd_id, trace=trace, observer=metrics)
    finally:
        if client:
            client.flush()
    path = OUTPUT / state["filename"]
    if path.is_symlink() or path.resolve().parent != OUTPUT:
        raise WorkflowError("Unexpected preparation sheet location.")
    return Analysis(state, perf_counter() - start, metrics.tokens, path.read_bytes())


@controlled
async def analyse_private(docs: Documents, *, company="", title="", progress=None):
    start = perf_counter()
    metrics = RunMetrics(progress)
    ACTIVE.get().metrics = metrics
    state = await run_private(docs, metrics)
    payload = json.loads(state.pop("private_sheet"))
    control = ACTIVE.get()
    payload["model_calls"] = control.calls
    payload["metrics"] = metrics.snapshot(control)
    if company or title:
        payload["role"] = {"company": company.strip(), "title": title.strip()}
    payload["usage_complete"] = all(row["usage_complete"] for row in payload["metrics"].values())
    sheet = json.dumps(payload, indent=2, ensure_ascii=False).encode()
    return Analysis(state, perf_counter() - start, metrics.tokens if len(metrics.counts)==control.calls else None, sheet)


def main():
    options = samples()
    parser = argparse.ArgumentParser(description="SkillAlign AI")
    parser.add_argument("--resume", choices=options["resumes"], default="resume_01")
    parser.add_argument("--jd", choices=options["job_descriptions"], default="jd_01")
    parser.add_argument("--trace", action="store_true", help="Send masked traces to Langfuse")
    args = parser.parse_args()
    try:
        result = asyncio.run(analyse(args.resume, args.jd, tracing=args.trace,
                                     progress=lambda i, label: print(f"{i+1}/3 {label}")))
    except WorkflowError as exc:
        parser.error(str(exc))
    except Exception:
        parser.error("Check local Ollama, Node.js and MCP dependencies.")
    print(result.sheet.decode())
    tokens = result.tokens if result.tokens is not None else "unavailable"
    print(f"{result.seconds:.2f}s | Tokens: {tokens} | outputs/{result.state['filename']}")


if __name__ == "__main__":
    main()
