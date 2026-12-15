"""SkillAlign's two local stdio tools."""
import json
import os
from pathlib import Path
from typing import Literal
from uuid import uuid4

from mcp.server.fastmcp import FastMCP

from .schemas import Contract, PrepRequest, Text
from .scoring import compute_skill_overlap as score

mcp = FastMCP("SkillAlign")
OUTPUT = Path(__file__).resolve().parents[2] / "outputs"


class OverlapResponse(Contract):
    """FastMCP needs explicit fields for the scorer's computed properties."""

    matched_skills: list[str]
    missing_skills: list[str]
    matched_count: int
    missing_count: int
    required_count: int
    status: Literal["scored", "unscorable"]
    coverage_percentage: float | None


@mcp.tool()
def compute_skill_overlap(resume_skills: list[Text], jd_skills: list[Text]) -> OverlapResponse:
    """Return matched and missing JD skills, counts and coverage."""
    gap = score(resume_skills, jd_skills)
    return OverlapResponse.model_validate(gap.model_dump(mode="json"))


def _write_sheet(sheet: dict) -> str:
    OUTPUT.mkdir(mode=0o700, exist_ok=True)
    name = f"prep_{uuid4().hex}.json"
    # Pin the directory and create exclusively, including on filename collisions.
    directory = os.open(OUTPUT, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(sheet, stream, indent=2, ensure_ascii=False)
    except FileExistsError:
        raise ValueError("Prep sheet already exists") from None
    finally:
        os.close(directory)
    return name


@mcp.tool()
def save_prep_sheet(sheet: PrepRequest, memory_only: bool = False) -> dict[str, str]:
    """Save a validated prep sheet using original skill lists and JD-linked questions."""
    gap = score(sheet.resume_skills, sheet.jd_skills)
    required = set(gap.matched_skills + gap.missing_skills)
    targets = {item.skill for item in sheet.questions}
    focus = set(gap.missing_skills or gap.matched_skills)
    if not targets <= required or (focus and not targets.intersection(focus) and not sheet.warnings):
        raise ValueError("Expected questions linked to the selected JD skills")
    payload = {"gap": gap.model_dump(mode="json"),
               "questions": [q.model_dump(exclude_none=True) for q in sheet.questions]}
    if sheet.matched_evidence is not None:
        if {s.skill for s in sheet.matched_evidence} != set(gap.matched_skills):
            raise ValueError("Evidence must cover the matched skills")
        payload["matched_evidence"] = [s.model_dump() for s in sheet.matched_evidence]
    if sheet.warnings:
        payload["warnings"] = sheet.warnings
    if sheet.suggestions is not None:
        if set(sheet.suggestions) != targets or not targets <= focus:
            raise ValueError("Unexpected practice target")
        payload["suggestions"] = sheet.suggestions
    if not required:
        payload["message"] = "Provide a job description with explicit skill requirements."
    if memory_only:
        return {"content": json.dumps(payload, ensure_ascii=False)}
    try:
        return {"filename": _write_sheet(payload)}
    except OSError:
        raise ValueError("Cannot write to the prep sheet directory") from None


if __name__ == "__main__":
    mcp.run(transport="stdio")
