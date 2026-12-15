"""Run with python -m eval.run_eval from the project root."""
from langfuse.experiment import Evaluation
import json
import logging
import time
from datetime import datetime, timezone
from uuid import uuid4

from src.agent.graph import run_workflow, WorkflowError
from src.agent.mcp_server import OUTPUT
from src.agent.schemas import Extraction, GapResult, PrepRequest
from src.app import RunMetrics
from eval.cloud import HERE, connect
from eval.metrics import measure


class Capture(RunMetrics):
    """Keep successfully validated stages even if a subsequent stage fails."""
    def __init__(self):
        super().__init__()
        self.partial = {}

    async def on_chain_end(self, outputs, **kwargs):
        if isinstance(outputs, dict):
            ext = outputs.get("extraction")
            if isinstance(ext, Extraction):
                for side in ("resume", "jd"):
                    self.partial[side] = [v.skill for v in getattr(ext, side)]
            gap = outputs.get("gap")
            if isinstance(gap, GapResult):
                self.partial["gap"] = gap.model_dump(mode="json")


async def execute(item, session):
    metrics = Capture()
    row = {"valid": False, "status": "failed"}
    session.handler.last_trace_id = None
    start = time.perf_counter()
    try:
        state = await run_workflow(**item.input, trace=session, observer=metrics)
        sheet = json.loads((OUTPUT / state["filename"]).read_bytes())
        gap = sheet.pop("gap")
        sheet.pop("message", None)
        PrepRequest.model_validate({**state["skills"].model_dump(), **sheet})
        if gap != state["gap"].model_dump(mode="json"):
            raise ValueError("Saved score mismatch")
        row.update(valid=True, questions=sheet["questions"])
    except WorkflowError as exc:
        row["error"] = str(exc)
        if str(exc) == "Empty sample document":
            row["status"] = "empty_input"
    except Exception as exc:
        row["error"] = type(exc).__name__
    row.update(metrics.partial, seconds=round(time.perf_counter()-start, 3),
               tokens=metrics.tokens, trace_id=session.handler.last_trace_id)
    if "gap" in row:
        row["status"] = row["gap"]["status"]
    if row["status"] == "empty_input":
        row["tokens"] = 0
    row["scores"] = measure(row, item.expected_output)
    return row



def numeric_scores(*, output, **kwargs):
    return [Evaluation(name=k, value=float(v), data_type="NUMERIC")
            for k, v in output["scores"].items()]


def main():
    client, dataset, items, session = connect()
    run = datetime.now(timezone.utc).strftime("experiment-%Y%m%d-%H%M%S-") + uuid4().hex[:5]
    report = {"run": run, "dataset_id": dataset.id, "session": session.session_id, "rows": {}}
    directory = HERE / "runs"
    directory.mkdir(exist_ok=True)
    path = directory / (run + ".json")

    async def task(*, item):
        key = item.metadata["case"]
        row = await execute(item, session)
        report["rows"][key] = row
        path.write_text(json.dumps(report, indent=2) + "\n")
        print(key, row["status"], row.get("error", "ok"), row["seconds"], row["tokens"], flush=True)
        return {"scores": row["scores"], "gap": row.get("gap"), "status": row["status"]}

    print(run, flush=True)
    dataset.run_experiment(name="SkillAlign", run_name=run, task=task,
                           evaluators=[numeric_scores], max_concurrency=1)
    client.flush()
    if set(report["rows"]) != set(items):
        raise RuntimeError("Incomplete experiment. Check the saved rows.")


if __name__ == "__main__":
    logging.getLogger("langfuse").setLevel(logging.CRITICAL)
    main()
