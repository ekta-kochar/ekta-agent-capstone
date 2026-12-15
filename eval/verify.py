"""Read back trace IDs and every numeric score from Langfuse Cloud."""
from datetime import datetime, timezone, timedelta
import json
import math
from pathlib import Path
import sys

from eval.cloud import HERE, ROOT, cloud_client


def verify(path):
    client = cloud_client()[1]
    report = json.loads(path.read_text())
    run = report["run"]
    start = datetime.strptime("-".join(run.split("-")[1:3]), "%Y%m%d-%H%M%S")
    entries = client.api.experiments.list_items(
        from_start_time=start.replace(tzinfo=timezone.utc)-timedelta(minutes=5),
        experiment_name=run, dataset_id=report["dataset_id"], limit=50).data
    trace_ids = {e.trace_id for e in entries}
    evidence = {"run": run, "experiment_items": len(entries), "cases": {}}
    for key, row in sorted(report["rows"].items()):
        tid = row["trace_id"]
        obs = client.api.observations.get_many(trace_id=tid, limit=100,
                                              fields="core,basic,prompt,usage").data
        scores = client.api.scores_v3.get_many_v3(trace_id=tid, limit=100).data
        values = {s.name: s.value for s in scores}
        if not obs or not all(k in values and math.isclose(values[k], v, abs_tol=1e-6)
                              for k, v in row["scores"].items()):
            raise RuntimeError(f"Missing observations or scores for {key}")
        evidence["cases"][key] = {
            "url": client.get_trace_url(trace_id=tid), "scores": len(values),
            "experiment_link": tid in trace_ids,
            "stages": [s for s in ("extract_skills", "score_gap", "generate_questions")
                       if any(o.name == s for o in obs)],
            "prompts": sorted([f"{o.prompt_name} v{o.prompt_version}" for o in obs if o.prompt_name]),
        }
    dest = ROOT / "docs/langfuse_traces" / f"{run}.json"
    dest.write_text(json.dumps(evidence, indent=2)+"\n")
    print(run, len(entries), len(evidence["cases"]), sum(x["scores"] for x in evidence["cases"].values()))
    if run.startswith("experiment-") and (len(entries) != 15 or
            trace_ids != {row["trace_id"] for row in report["rows"].values()}):
        raise RuntimeError("Experiment linkage incomplete")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
