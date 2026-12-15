import json
import os
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from src.app import RunMetrics

APP = Path(__file__).resolve().parents[1] / "streamlit_app.py"


def test_unknown_usage():
    metrics = RunMetrics()
    assert metrics.tokens is None
    metrics.counts = [25, None]
    assert metrics.tokens is None


def test_selectors():
    ui = AppTest.from_file(str(APP), default_timeout=30).run()
    ui.radio[0].set_value("Try a Demo").run()
    assert not ui.exception and not ui.error
    assert not ui.toggle[0].value
    assert "Tableau" in ui.session_state["docs"].resume
    ui.selectbox[0].set_value("resume_02").run()
    assert "Excel" in ui.session_state["docs"].resume
    assert "Azure" in ui.session_state["docs"].jd


@pytest.mark.skipif(os.getenv("SKILLALIGN_LIVE") != "1", reason="local Ollama required")
def test_analyse_and_change():
    ui = AppTest.from_file(str(APP), default_timeout=180).run()
    ui.radio[0].set_value("Try a Demo").run()
    ui.button[0].click().run()
    assert not ui.exception and not ui.error
    result = ui.session_state["result"]
    print(result.seconds, result.tokens)
    assert result.tokens > 0
    sheet = json.loads(result.sheet)
    assert sheet["gap"]["coverage_percentage"] == 60
    assert {q["skill"] for q in sheet["questions"]} == {"Azure", "NLP"}
    assert len(sheet["questions"]) == 3
    assert len(ui.get("download_button")) == 2
    ui.selectbox[1].set_value("jd_02").run()
    assert "result" not in ui.session_state
    assert not ui.get("download_button")


def test_personal_mode_and_clear():
    ui = AppTest.from_file(str(APP), default_timeout=30).run()
    assert ui.radio[0].value == "Analyse My CV"
    assert not ui.toggle
    ui.button[1].click().run()
    assert ui.error
    ui.radio[1].set_value("Paste text").run()
    ui.text_area(key="cv_text").set_value("My CV uses Python.")
    ui.text_area(key="job_text").set_value("We need SQL.").run()
    assert any(t.value == "We need SQL." for t in ui.text)
    ui.button[0].click().run()
    assert not ui.text_area(key="job_text").value
    assert not ui.text_area(key="cv_text").value
    assert not ui.exception


@pytest.mark.parametrize("empty", [False, True])
def test_pasted_analyst_cv(monkeypatch, empty):
    from src.agent import graph

    cv = ("I work as a data analyst with two years of experience.\n"
          "I use Python and SQL to analyse customer data.\n"
          "I create interactive dashboards using Power BI and\n"
          "prepare monthly reports using Excel.")
    jd = ("We are seeking a data analyst with experience in\n"
          "Python, SQL, Power BI, Excel, Tableau and Docker.")
    skills = ["Python", "SQL", "Power BI", "Excel"]
    required = skills + ["Tableau", "Docker"]
    seen = []

    async def replay(model, prompt, data, schema, managed):
        if schema is graph.Extraction:
            seen.append(data)
            return schema(resume=[dict(skill=s, evidence=s) for s in ([] if empty else skills)],
                          jd=[dict(skill=s, evidence=s) for s in required])
        return {level: dict(question=f"How would you use {skill} at {level} level?",
                            answer_points=["Show a task", "Check the result"])
                for level, skill in data["skills"].items()}

    monkeypatch.setattr(graph, "_ask", replay)
    ui = AppTest.from_file(str(APP), default_timeout=30).run()
    ui.radio[1].set_value("Paste text").run()
    ui.text_area(key="cv_text").set_value(cv)
    ui.text_area(key="job_text").set_value(jd)
    ui.button[1].click().run()
    assert not ui.exception and seen == [dict(resume=cv, jd=jd)]
    if empty:
        assert "Score withheld" in ui.error[0].value
        assert "result" not in ui.session_state
        assert not ui.get("download_button")
    else:
        assert not ui.error
        gap = ui.session_state["result"].state["gap"]
        assert gap.coverage_percentage == 66.67
        assert list(gap.matched_skills) == skills
        assert gap.missing_skills == ("Tableau", "Docker")
