"""Oracle consistency and stage isolation, without an LLM or Cloud access."""
import pytest

from eval.cloud import cases
from eval.metrics import measure
from src.agent.scoring import compute_skill_overlap
from src.app import samples


@pytest.mark.parametrize("case", cases(), ids=lambda case: case["id"])
def test_frozen_labels(case):
    gold = case["expected"]
    if gold["status"] == "empty_input":
        assert gold["coverage_percentage"] is None
        return
    gap = compute_skill_overlap(gold["resume"], gold["jd"]).model_dump(mode="json")
    assert gap == {key: gold[key] for key in gap}


def test_failures_and_partial_credit():
    gold = cases()[1]["expected"]
    row = dict(valid=False, status="failed", seconds=2, tokens=None)
    scores = measure(row, gold)
    assert scores["fn"] == 6
    assert not any(scores[k] for k in ("f1", "matched_skills", "missing_skills",
                                       "coverage_exact", "schema_valid", "question_targeting"))
    assert "tokens" not in scores
    row.update(resume=["Python", "SQL", "SQL"], jd=["Excel", "SQL"])
    scores = measure(row, gold)
    assert (scores["tp"], scores["fp"], scores["fn"]) == (3, 1, 3)
    assert scores["precision"] == .75
    assert scores["recall"] == .5
    assert scores["f1"] == .6


def test_expected_rejection_does_not_inflate_schema_validity():
    gold = cases()[10]["expected"]
    scores = measure(dict(status="empty_input", valid=False, tokens=0, seconds=1), gold)
    assert scores["coverage_exact"] == 1
    assert scores["schema_valid"] == 0
    assert "f1" not in scores


def test_eval_samples_hidden_from_demo():
    assert len(cases()) == 15
    assert all("_eval_" not in k for group in samples().values() for k in group)


def test_e04_regression_complete_question_contract():
    """Replay E04 with the observed v3 failure shape and a deterministic model stub."""
    import asyncio
    import json
    from types import SimpleNamespace

    import pytest
    from pydantic import ValidationError

    from src.agent.graph import run_workflow
    from src.agent.mcp_server import OUTPUT
    from src.agent.schemas import QuestionBatch
    from unittest.mock import patch

    case = cases()[3]
    fragment = {"question": "What is", "answer_points": ["Syntax", "Types"]}
    with pytest.raises(ValidationError, match="question"):
        QuestionBatch(beginner=fragment, intermediate=fragment, advanced=fragment)

    class Replay:
        def bind(self, **kwargs):
            return self

        async def ainvoke(self, messages):
            request = json.loads(messages[1][1])
            if "resume" in request:
                result = {k: [{"skill": s, "evidence": s} for s in case["expected"][k]]
                          for k in ("resume", "jd")}
            else:
                assert set(request["skills"].values()) == {"Python"}
                result = {
                    level: {"question": question, "answer_points": ["Syntax", "Types"]}
                    for level, question in zip(("beginner", "intermediate", "advanced"),
                        ("What is Python?", "How would you read a CSV in Python?",
                         "How would you debug a Python KeyError?"))
                }
            return SimpleNamespace(content=json.dumps(result), response_metadata={})

    with patch("src.agent.graph.ChatOllama", return_value=Replay()):
        state = asyncio.run(run_workflow(**case["input"]))
    path = OUTPUT / state["filename"]
    try:
        assert len(state["questions"]) == 3
        assert state["gap"].coverage_percentage == 0
    finally:
        path.unlink()


def test_three_question_targeting():
    gold = cases()[0]["expected"]
    skills = gold["missing_skills"]
    questions = [{"skill": s, "question": f"How would you use {s}?"}
                 for s in (skills * 3)[:3]]
    row = dict(valid=True, status="scored", seconds=2, tokens=10, questions=questions)
    assert measure(row, gold)["question_targeting"] == 1
    questions.pop()
    assert measure(row, gold)["question_targeting"] == 0
