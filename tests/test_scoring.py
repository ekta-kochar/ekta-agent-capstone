import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from src.agent.schemas import Documents, Extraction, GapResult
from src.agent.scoring import compute_skill_overlap as score


def test_reference():
    result = score(["Python", "SQL", "Excel"], ["Python", "SQL", "Docker"])
    assert result.model_dump(mode="json") == {
        "matched_skills": ["Python", "SQL"],
        "missing_skills": ["Docker"],
        "matched_count": 2,
        "missing_count": 1,
        "required_count": 3,
        "coverage_percentage": 66.67,
        "status": "scored",
    }


@pytest.mark.parametrize("resume,jd,matched,missing,percentage", [
    ([" JS ", "javascript", "SQL", "extra"],
     ["JavaScript", "js", " structured query language ", "sql"],
     ("JavaScript", "structured query language"), (), 100),
    (["Natural Language Processing", "ml"], ["NLP", "Machine Learning"],
     ("NLP", "Machine Learning"), (), 100),
    (["C++", "Java"], ["C#", "C", "JavaScript"], (), ("C#", "C", "JavaScript"), 0),
    (["C#", "C++"], ["c++", "C#", "C"], ("c++", "C#"), ("C",), 66.67),
    (["python"], [" SQL ", "sql", "PYTHON", "Docker"], ("PYTHON",), ("SQL", "Docker"), 33.33),
    ([], ["R"], (), ("R",), 0),
    (["Python"], [], (), (), None),
    ([], [], (), (), None),
])
def test_overlap(resume, jd, matched, missing, percentage):
    result = score(resume, jd)
    assert result.matched_skills == matched
    assert result.missing_skills == missing
    assert result.coverage_percentage == percentage
    assert result.status == ("scored" if jd else "unscorable")


@pytest.mark.parametrize("bad", ["Python", None, [" "], [False], [1]])
def test_bad_input(bad):
    with pytest.raises(ValidationError):
        score(bad, ["Python"])
    with pytest.raises(ValidationError):
        score([], bad)


@pytest.mark.parametrize("extra", [{"coverage_percentage": 100}, {"matched_count": 3}])
def test_cannot_supply_metrics(extra):
    with pytest.raises(ValidationError):
        GapResult(matched_skills=(), missing_skills=("Docker",), **extra)


@pytest.mark.parametrize("field", ["resume", "jd"])
def test_blank_document(field):
    with pytest.raises(ValidationError):
        Documents(**{**dict(resume="skills", jd="requirements"), field: "  "})


@pytest.mark.parametrize("entry", [{"skill": "R"}, {"skill": "SQL", "evidence": " "}, "SQL"])
def test_invalid_extraction(entry):
    with pytest.raises(ValidationError):
        Extraction(resume=[entry], jd=[])


@pytest.mark.parametrize("skill,quote", [("Java", "JavaScript"), ("C", "C++"), ("SQL", "SQL")])
def test_unsupported_evidence(skill, quote):
    data = Extraction(resume=[dict(skill=skill, evidence=quote)], jd=[])
    with pytest.raises(ValueError, match="Unsupported resume"):
        data.check_evidence(Documents(resume="JavaScript and C++", jd="SQL"))


def test_public_pair_with_hand_labelled_skills():
    root = Path(__file__).resolve().parents[1] / "data"
    manifest = json.loads((root / "manifest.json").read_text())
    query, = json.loads((root / "sample_queries.json").read_text())
    samples = root / "samples"

    def read(group, key):
        path = (samples / manifest[group][query[key]]).resolve()
        assert path.is_relative_to(samples) and path.suffix == ".txt"
        return path.read_text()

    docs = Documents(resume=read("resumes", "resume_id"), jd=read("job_descriptions", "jd_id"))
    resume = ["Python", "SQL", "Java", "Tableau", "Docker"]
    jd = ["SQL", "Python", "Azure", "Docker", "NLP"]
    Extraction(resume=[dict(skill=s, evidence=s) for s in resume],
               jd=[dict(skill=s, evidence=s) for s in jd]).check_evidence(docs)
    result = score(resume, jd)
    assert result.matched_skills == ("SQL", "Python", "Docker")
    assert result.missing_skills == ("Azure", "NLP")
    assert result.coverage_percentage == 60
