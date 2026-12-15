"""Synthetic test documents generated entirely in memory."""
import asyncio
from io import BytesIO
from pathlib import Path
import json
import os
from textwrap import wrap
from zipfile import ZipFile

import pytest
from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas

from src.agent.schemas import Documents
from src.app import analyse_private
from src.documents import DocumentError, chunks, parse_cv, validate_text
from src.prep_pdf import render_pdf

PAGE1 = """Alex Sample
Data analyst | Cambridge
PROFILE
Research analyst with five years of experience supporting clinical operations and reporting.
I work with programme managers to define quality measures, document assumptions and
turn incomplete weekly submissions into reliable summaries for operational reviews.

EXPERIENCE
Northbank Research Cooperative | Senior analyst | 2023 to present
Built Python scripts to validate daily submissions from twelve partner sites. Flagged
duplicate identifiers and impossible dates before publication, cutting manual review
from two days to four hours. Presented exceptions to nontechnical staff each Friday.
Wrote SQL queries to reconcile appointment records and attendance totals across sites.
Worked with finance to resolve discrepancies before the end of each reporting period.
Developed onboarding materials and coached two new analysts in reproducible reporting.
Reviewed weekly requests and documented which historical comparisons were defensible.
Partnered with operations to redesign the monthly board report around decisions rather
than raw totals. Prepared short briefings for senior stakeholders and field coordinators.
"""

PAGE2 = """EARLIER EXPERIENCE
Riverside Monitoring Trust | Research assistant | 2020 to 2023
Maintained field survey records across eight regions and reconciled inconsistent codes
with the original collectors. Trained volunteers to check forms before submitting them.
Built Tableau dashboards that let programme leads compare recruitment and retention
across regions without requesting a new spreadsheet every week. Collected feedback,
revised colour choices for accessibility and published a short glossary.

SELECTED PROJECT
Created a regional monitoring workbook in Excel with protected formulas and separate
input and reporting sheets. Tested the workbook against previous monthly reports.
Investigated missing records with coordinators and wrote a guide to common exceptions.
Delivered a handover workshop and recorded decisions on revisions to the indicators.

EDUCATION
Master of Science in Environmental Studies, 2020
Dissertation on variation in field observations across repeated seasonal surveys.
"""

JD = """Senior Data Analyst
Meridian Field Services | Full time | Hybrid

About the team
We coordinate regional services and help local teams understand how their programmes
are performing. The reporting team works closely with operations, engineering and
finance to produce dependable summaries and investigate anomalies.

Responsibilities
You will own the weekly reporting cycle, check new submissions and explain changes
to programme leads. Work with engineers to resolve recurring problems at source.
Maintain clear definitions for shared indicators and document changes to calculations.
Design dashboards and provide practical training for colleagues who use them.
Review work from junior analysts and help teams agree realistic delivery schedules.

Essential technical requirements
Use Python to automate validation and clean records from several sources.
Write SQL queries to join tables, identify duplicates and reconcile totals.
Build accessible visual reports in Tableau for department managers.
Package reporting scripts with Docker for deployment across regional offices.

Working arrangements
This role reports to the head of operations. Applicants should provide examples of
clear written communication and ownership of reporting decisions. Interviews include
a short exercise explaining conflicting figures to a nontechnical audience.
"""


def pdf(*pages):
    out = BytesIO()
    canvas = Canvas(out)
    for page in pages:
        text = canvas.beginText(45, 790)
        text.setFont("Helvetica", 10)
        for line in page.splitlines():
            for part in wrap(line, 94) or [""]:
                text.textLine(part)
        canvas.drawText(text)
        canvas.showPage()
    canvas.save()
    return out.getvalue()


def docx(first=PAGE1, second=PAGE2):
    out = BytesIO()
    with ZipFile(out, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", f"""
        <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
        <w:body><w:p><w:r><w:t>{first}</w:t></w:r></w:p>
        <w:tbl><w:tr><w:tc><w:p><w:r><w:t>{second}</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
        </w:body></w:document>""")
    return out.getvalue()


def test_document_formats():
    for name, content in [("cv.PDF", pdf(PAGE1, PAGE2)), ("cv.docx", docx()),
                          ("cv.txt", (PAGE1 + PAGE2).encode())]:
        text = parse_cv(name, content)
        assert "Python" in text and "Tableau" in text and "seasonal surveys" in text


@pytest.mark.parametrize("name,content", [
    ("cv.pdf", b"%PDF-broken"), ("cv.docx", b"not a zip"), ("cv.txt", b"\x00X"),
    ("cv.txt", b"  "), ("cv.txt", b"\xff"), ("cv.png", b"bad"),
    ("cv.pdf", pdf(PAGE1, "")), ("cv.txt", b"a"*5_242_881),
], ids=["broken-pdf","broken-docx","binary","blank","encoding","unsupported","blank-page","large"])
def test_bad_document(name, content):
    with pytest.raises(DocumentError):
        parse_cv(name, content)


def test_no_truncation():
    long = (PAGE1 + PAGE2 + " café ") * 8
    parts = list(chunks(long))
    assert len(parts) > 2 and "".join(parts) == long
    with pytest.raises(DocumentError):
        validate_text("x"*60001)


@pytest.mark.skipif(os.getenv("SKILLALIGN_LIVE") != "1", reason="requires Ollama")
def test_private_workflow():
    docs = Documents(resume=parse_cv("cv.pdf", pdf(PAGE1, PAGE2)), jd=JD)
    result = asyncio.run(analyse_private(docs, company="Meridian", title="Senior Data Analyst"))
    data = json.loads(result.sheet)
    print(result.seconds, result.tokens, data["gap"])
    assert data["role"]["company"] == "Meridian"
    assert {"Python", "SQL", "Tableau"} <= set(data["gap"]["matched_skills"])
    assert "Docker" in data["gap"]["missing_skills"]
    assert "Meridian" in PdfReader(BytesIO(render_pdf(result.sheet))).pages[0].extract_text()


@pytest.mark.skipif(os.getenv("SKILLALIGN_LIVE") != "1", reason="requires Ollama")
def test_docx_upload_and_download(monkeypatch):
    from streamlit.testing.v1 import AppTest
    from src.agent.mcp_server import OUTPUT
    import src.app

    monkeypatch.setattr(src.app, "cloud_client", lambda: pytest.fail("Unexpected cloud access"))
    before = set(OUTPUT.iterdir())
    ui = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "streamlit_app.py"), default_timeout=240).run()
    ui.get("file_uploader")[0].set_value(("analyst.docx", docx(),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"))
    ui.text_area(key="job_text").set_value(JD)
    ui.text_input(key="company").set_value("Meridian")
    ui.text_input(key="title").set_value("Senior Data Analyst")
    ui.button[1].click().run()
    assert not ui.exception and not ui.error
    assert len(ui.get("download_button")) == 2
    result = ui.session_state["result"]
    assert set(result.state["gap"].missing_skills) == {"Docker"}
    assert result.state["gap"].coverage_percentage == 75
    assert len(result.state["questions"]) == 3
    assert set(OUTPUT.iterdir()) == before
    ui.button[0].click().run()
    assert "result" not in ui.session_state
    assert not ui.get("file_uploader")[0].value
    assert not ui.get("download_button")


def test_late_sections_and_separate_sources(monkeypatch):
    from src.agent import graph
    seen = {"resume": [], "jd": []}

    async def stub(model, prompt, data, schema, managed):
        for field in seen:
            seen[field].append(data[field])
        return schema(**{k: [{"skill":s, "evidence":s} for s in ("Python","Docker","Tableau")
                             if s in text] for k,text in data.items()})

    monkeypatch.setattr(graph, "_ask", stub)
    docs = Documents(resume=PAGE1 * 8 + PAGE2, jd=JD * 6)
    result = asyncio.run(graph.extract_documents(None, docs))
    for field, parts in seen.items():
        assert len(parts) > 1 and "".join(parts) == getattr(docs,field)
    assert {s.skill for s in result.resume} == {"Python", "Tableau"}
    assert {s.skill for s in result.jd} == {"Python", "Docker", "Tableau"}
