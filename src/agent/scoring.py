"""Compare known skill lists without calling a model or accessing files."""
from .schemas import GapResult, SkillLists

ALIASES = {
    "js": "javascript",
    "structured query language": "sql",
    "ml": "machine learning",
    "nlp": "natural language processing",
}


def _key(skill: str) -> str:
    folded = skill.casefold()
    return ALIASES.get(folded, folded)


def compute_skill_overlap(resume_skills: list[str], jd_skills: list[str]) -> GapResult:
    """Use the first trimmed JD spelling and preserve JD order in both groups."""
    inputs = SkillLists(resume_skills=resume_skills, jd_skills=jd_skills)
    known = {_key(skill) for skill in inputs.resume_skills}
    required = {}
    for skill in inputs.jd_skills:
        required.setdefault(_key(skill), skill)
    return GapResult(
        matched_skills=tuple(v for k, v in required.items() if k in known),
        missing_skills=tuple(v for k, v in required.items() if k not in known),
    )
