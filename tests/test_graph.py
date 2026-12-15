"""Deterministic graph tests with scripted model responses and real MCP tools."""
import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from src.agent import graph
from src.agent.mcp_server import OUTPUT


class ScriptedModel:
    def __init__(self, *responses):
        self.responses = iter(responses)

    def bind(self, **options):
        return self

    async def ainvoke(self, messages):
        return SimpleNamespace(content=next(self.responses), response_metadata={})


def extraction(resume, jd):
    return json.dumps({key: [{"skill": s, "evidence": s} for s in skills]
                       for key, skills in [("resume", resume), ("jd", jd)]})


@pytest.mark.parametrize("ids", [("", "jd_01"), ("resume_01", " "), ("jd_01", "resume_01")])
def test_ids(ids):
    with pytest.raises(graph.WorkflowError):
        asyncio.run(graph.run_workflow(*ids))


@pytest.mark.parametrize("jd", [[], ["Python"]])
def test_coverage_branches(monkeypatch, jd):
    questions = {level: {"question": f"How have you used Python for {level} tasks?",
                         "answer_points": ["Use a script", "Check its output"]}
                 for level in ("beginner","intermediate","advanced")} if jd else {}
    model = ScriptedModel(extraction(["Python"], jd), json.dumps(questions))
    monkeypatch.setattr(graph, "ChatOllama", lambda **kwargs: model)
    result = asyncio.run(graph.run_workflow("resume_02", "jd_02"))
    path = OUTPUT / result["filename"]
    try:
        saved = json.loads(path.read_text())
        assert [q["question"] for q in saved["questions"]] == [q["question"] for q in questions.values()]
        if jd:
            assert saved["gap"]["coverage_percentage"] == 100
        else:
            assert saved["gap"]["coverage_percentage"] is None
            assert "Provide" in saved["message"]
    finally:
        path.unlink()


@pytest.mark.parametrize("responses,reason", [
    (["not JSON"], "Invalid structured"),
    ([extraction(["Rust"], [])], "Invalid evidence"),
])
def test_invalid_output(monkeypatch, responses, reason):
    monkeypatch.setattr(graph, "ChatOllama", lambda **kwargs: ScriptedModel(*responses))
    before = set(OUTPUT.glob("*.json"))
    with pytest.raises(graph.WorkflowError, match=reason):
        asyncio.run(graph.run_workflow("resume_02", "jd_02"))
    assert set(OUTPUT.glob("*.json")) == before


def test_empty_document():
    read = AsyncMock()
    read.ainvoke.side_effect = [" ", "Python"]
    flow = graph.build_graph({"read_text_file": read}, ScriptedModel())
    assert flow.config["recursion_limit"] == 6
    assert set(flow.nodes) - {"__start__"} == {"extract_skills", "score_gap", "generate_questions"}
    with pytest.raises(graph.ValidationError):
        asyncio.run(flow.ainvoke({"resume_id": "resume_01", "jd_id": "jd_01"}))


@pytest.mark.parametrize("skill,evidence,source", [
    ("SQL", "The role requires SQL", "The role requires Python, SQL and Docker."),
    ("Docker", "Table: and Docker.", "Tableau and Docker."),
    ("Java", "Java", "JavaScript"),
])
def test_short_quotes_still_require_literal_skill_support(skill, evidence, source):
    result = graph.Extraction(resume=[{"skill": skill, "evidence": evidence}], jd=[])
    with pytest.raises(ValueError, match="Unsupported"):
        result.check_evidence(graph.Documents(resume=source, jd="Python"))


def test_unrelated_docker_example_is_rejected(monkeypatch):
    class CheckPrompt(ScriptedModel):
        async def ainvoke(self, messages):
            assert "Docker" not in messages[0][1]
            return await super().ainvoke(messages)

    wrong = json.dumps({"beginner":{"question":"How do you package a script?",
                                      "answer_points":["One","Two"]}})
    model = CheckPrompt(extraction(["Python"], ["Azure"]), wrong)
    monkeypatch.setattr(graph, "ChatOllama", lambda **kwargs: model)
    result = asyncio.run(graph.run_workflow("resume_01","jd_01"))
    path = OUTPUT / result["filename"]
    try:
        saved = json.loads(path.read_text())
        assert not saved["questions"] and saved["warnings"]
        assert saved["gap"]["coverage_percentage"] == 0
    finally:
        path.unlink()


def test_private_batch_keeps_valid_items_and_stays_local(monkeypatch):
    from src.app import analyse_private
    batch = {
        "beginner": {"question": "What is JS?", "answer_points": ["Language", "Events"]},
        "intermediate": {"question": "How would you use MySQL?", "answer_points": ["A", "B"]},
        "advanced": {"question": "How would you debug JavaScript?", "answer_points": ["Logs", "Test"]},
    }
    model = ScriptedModel(extraction(["Excel"], ["JavaScript", "SQL"]), json.dumps(batch))
    def local(**settings):
        assert settings["base_url"] == "http://127.0.0.1:11434"
        assert not settings["client_kwargs"]["trust_env"]
        return model

    monkeypatch.setenv("OLLAMA_BASE_URL", "https://example.invalid")
    monkeypatch.setattr(graph, "ChatOllama", local)
    docs = graph.Documents(resume="Excel", jd="JavaScript and SQL")
    before = set(OUTPUT.glob("*.json"))
    analysis = asyncio.run(analyse_private(docs))
    sheet = json.loads(analysis.sheet)
    assert sheet["warnings"] and sheet["model_calls"] == 2
    assert [q["difficulty"] for q in sheet["questions"]] == ["Beginner", "Advanced"]
    assert sheet["gap"]["missing_skills"] == ["JavaScript", "SQL"]
    assert set(OUTPUT.glob("*.json")) == before
    with pytest.raises(graph.WorkflowError, match="cannot be traced"):
        graph.build_graph({}, model, trace=object(), private_docs=docs)


@pytest.mark.parametrize("extended", [False, True])
def test_machine_learning_jd_quote_regression(extended):
    """Replay the two observed Qwen responses, including the invented colon."""
    cv = "I have experience in Python, SQL and machine learning."
    jd = "The candidate must have experience in Python, SQL,\nmachine learning, Docker and AWS."
    skills = ["Python", "SQL", "machine learning"]
    if extended:
        cv += "\nI have developed classification and regression models."
        skills += ["classification", "regression"]
    raw = json.loads(extraction(skills, ["Python", "SQL", "machine learning", "Docker", "AWS"]))
    if extended:
        raw["jd"][2]["evidence"] = "machine: learning"
    model = ScriptedModel(json.dumps(raw))
    docs = graph.Documents(resume=cv, jd=jd)
    verified = asyncio.run(graph.extract_documents(model, docs))
    assert verified.jd[2].evidence == "machine learning"
    assert [s.skill for s in verified.resume] == skills
    from src.agent.scoring import compute_skill_overlap
    gap = compute_skill_overlap([s.skill for s in verified.resume], [s.skill for s in verified.jd])
    assert gap.coverage_percentage == 60
    assert gap.missing_skills == ("Docker", "AWS")


@pytest.mark.parametrize("jd", ["machine vision", "no experience with machine learning",
                                 "machine learning or machine learning", "machine learningXYZ"])
def test_bad_quote_requires_unique_grounded_jd_label(jd):
    raw = json.loads(extraction(["Python"], ["machine learning"]))
    raw["jd"][0]["evidence"] = "machine: learning"
    with pytest.raises(ValueError, match="Unsupported jd"):
        asyncio.run(graph.extract_documents(ScriptedModel(json.dumps(raw)),
                                            graph.Documents(resume="Python", jd=jd)))
