"""Opt in with SKILLALIGN_LIVE=1. Real model, both MCP servers and saved sheets."""
import asyncio
import json
import os
from time import perf_counter

import pytest

from src.agent.graph import run_workflow
from src.agent.mcp_server import OUTPUT

pytestmark = pytest.mark.skipif(os.getenv("SKILLALIGN_LIVE") != "1", reason="local Ollama required")


@pytest.mark.parametrize("pair,resume,jd,missing,coverage", [
    ("01", {"Python", "SQL", "Java", "Tableau", "Docker"},
     {"SQL", "Python", "Azure", "Docker", "NLP"}, {"Azure", "NLP"}, 60),
    ("02", {"Python", "SQL", "Excel"}, {"Python", "SQL", "Docker"}, {"Docker"}, 66.67),
])
def test_live(pair, resume, jd, missing, coverage):
    start = perf_counter()
    result = asyncio.run(run_workflow(f"resume_{pair}", f"jd_{pair}"))
    print(pair, round(perf_counter() - start, 3), result["filename"])
    sheet = json.loads((OUTPUT / result["filename"]).read_text())
    print(sheet)
    for field, expected in [("resume", resume), ("jd", jd)]:
        labels = [s.skill for s in getattr(result["extraction"], field)]
        print(field, labels)
        assert set(labels) == expected
    assert sheet["gap"] == result["gap"].model_dump(mode="json")
    assert sheet["gap"]["coverage_percentage"] == coverage
    assert set(sheet["gap"]["missing_skills"]) == missing
    assert set(sheet["gap"]["matched_skills"]) == jd - missing
    assert {q["skill"] for q in sheet["questions"]} == missing
    assert len(sheet["matched_evidence"]) == len(jd - missing)
    assert set(sheet["suggestions"]) == missing
    assert len(sheet["questions"]) == 3
    assert {q["difficulty"] for q in sheet["questions"]} == {"Beginner","Intermediate","Advanced"}
    assert all(len(q["answer_points"]) >= 2 for q in sheet["questions"])
