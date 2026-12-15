import json
from io import BytesIO

import pytest
from pydantic import ValidationError
from pypdf import PdfReader

from src.agent.schemas import PracticeItem
from src.prep_pdf import render_pdf


@pytest.mark.parametrize("question,points", [
    ("Explain Docker.", ["one", "two"]),
    ("What is Docker?", ["one"]),
    ("What is Docker?", ["one", "One"]),
])
def test_invalid_practice(question, points):
    with pytest.raises(ValidationError):
        PracticeItem(question=question, answer_points=points)


def test_pdf_multiple_skills():
    skills = ["Docker", "NLP"]
    sample = {
        "gap": {"coverage_percentage": 33.33, "matched_count": 1, "required_count": 3,
                "missing_skills": skills},
        "matched_evidence": [{"skill": "SQL", "evidence": "Used SQL & Excel."}],
        "suggestions": {s: f"Practise {s}" for s in skills},
        "questions": [{"skill": s, "difficulty": level, "question": f"What is {s}?",
                       "answer_points": ["First point", "Second point"]}
                      for s in skills for level in ("Beginner", "Intermediate", "Advanced")],
    }
    pages = PdfReader(BytesIO(render_pdf(json.dumps(sample).encode()))).pages
    assert len(pages) == 2
    assert "Used SQL & Excel." in pages[0].extract_text()
    for skill, page in zip(skills, pages):
        text = page.extract_text()
        assert f"Practise {skill}" in text
        assert text.count("Second point") == 3
        assert text.index("BEGINNER") < text.index("INTERMEDIATE") < text.index("ADVANCED")
