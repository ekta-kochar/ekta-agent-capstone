"""Run two real examples and verify the ingested Langfuse Cloud records."""
import asyncio
import json
import logging
import time

from langfuse.api import NotFoundError

from src.agent.graph import run_workflow
from src.config import ROOT, STAGES, TAGS, TraceSession, cloud_client, sync_prompts

TOOLS = {"read_text_file": "extract_skills", "compute_skill_overlap": "score_gap",
         "save_prep_sheet": "generate_questions"}


def summarize(trace_id, rows, session):
    """Return only the metrics and identifiers needed for redacted evidence."""
    root = next((o for o in rows if o.name == "SkillAlign"), None)
    if not root or root.session_id != session.session_id:
        raise ValueError("Missing root or session")
    tags = root.metadata.get("tags", [])
    if isinstance(tags, str):
        tags = json.loads(tags)
    if not set(TAGS).issubset(tags):
        raise ValueError("Missing session or tags")
    observations = {o.id: o for o in rows}
    stages = {o.name: o for o in observations.values() if o.name in STAGES}
    if len(stages) != 3 or any(not s.end_time for s in stages.values()):
        raise ValueError("Missing stage timings")
    if stages["extract_skills"].end_time > stages["score_gap"].start_time or (
            stages["score_gap"].end_time > stages["generate_questions"].start_time):
        raise ValueError("Unexpected stage order")

    def parent_stage(obs):
        while obs.parent_observation_id in observations:
            obs = observations[obs.parent_observation_id]
            if obs.name in STAGES:
                return obs.name
        raise ValueError("Missing parent stage")

    tools = []
    generations = {}
    for obs in observations.values():
        if obs.name in TOOLS:
            if parent_stage(obs) != TOOLS[obs.name] or not obs.input or not obs.output:
                raise ValueError("Missing tool details")
            tools.append(obs.name)
        if obs.type.upper() == "GENERATION":
            generations.setdefault(parent_stage(obs), []).append(obs)
    if sorted(tools) != sorted([*TOOLS, "read_text_file"]):
        raise ValueError("Expected four tool calls")
    result = {}
    for name in STAGES:
        stage = stages[name]
        metrics = {"seconds": round((stage.end_time - stage.start_time).total_seconds(), 3)}
        if name == "score_gap":
            metrics["tokens"] = 0
        else:
            key = "extract" if name == "extract_skills" else "questions"
            prompt = session.prompts[key]
            calls = generations.get(name, [])
            if not calls or any((g.prompt_name, g.prompt_version) !=
                                (prompt.name, prompt.version) for g in calls):
                raise ValueError("Missing prompt link")

            def total(metric):
                counts = [(g.usage_details or {}).get(metric) for g in calls]
                return sum(counts) if None not in counts else None

            metrics.update(prompt=prompt.name, version=prompt.version,
                           tokens=total("total"), input_tokens=total("input"),
                           output_tokens=total("output"))
        result[name] = metrics
    return {"trace_id": trace_id, "session_id": session.session_id, "stages": result,
            "tools": sorted(tools)}


def verify(client, session, trace_id):
    deadline = time.monotonic() + 100
    while True:
        try:
            rows = client.api.observations.get_many(
                trace_id=trace_id, limit=100, fields="core,basic,metadata,usage,prompt,io"
            ).data
            return summarize(trace_id, rows, session)
        except (NotFoundError, ValueError):
            if time.monotonic() >= deadline:
                raise
            time.sleep(3)


async def main():
    public, client = cloud_client()
    if not client.auth_check():
        raise RuntimeError("Cloud authentication failed")
    session = TraceSession(public, sync_prompts(client))
    ids = {}
    try:
        for pair in ("01", "02"):
            result = await run_workflow(f"resume_{pair}", f"jd_{pair}", trace=session)
            ids[pair] = session.handler.last_trace_id
            print("Completed", pair, result["gap"].coverage_percentage)
    finally:
        client.flush()
    if None in ids.values() or len(set(ids.values())) != 2:
        raise ValueError("Expected distinct trace IDs")
    for pair, trace_id in ids.items():
        evidence = verify(client, session, trace_id)
        evidence["url"] = client.get_trace_url(trace_id=trace_id)
        path = ROOT / "docs/langfuse_traces" / f"{trace_id}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(evidence, indent=2) + "\n")
        print("Verified", pair, evidence["url"], evidence["stages"])


if __name__ == "__main__":
    logging.getLogger("langfuse").setLevel(logging.CRITICAL)
    try:
        asyncio.run(main())
    except Exception as exc:
        # HTTP exception text can contain credentials, headers or request content.
        raise SystemExit(f"Cloud verification incomplete ({type(exc).__name__}). "
                         "Check .env, project permissions, prompt labels and Ollama.") from None
