"""Validated data contracts for skill extraction and scoring."""
import re
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, StringConstraints, computed_field, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Documents(Contract):
    resume: Text
    jd: Text


class Skill(Contract):
    skill: Text
    evidence: Text


class Extraction(Contract):
    resume: list[Skill]
    jd: list[Skill]

    def check_evidence(self, documents: Documents) -> None:
        for source in ("resume", "jd"):
            for item in getattr(self, source):
                pattern = rf"(?<![\w+#]){re.escape(item.skill)}(?![\w+#])"
                if item.evidence not in getattr(documents, source) or not re.search(
                    pattern, item.evidence, re.IGNORECASE
                ):
                    raise ValueError(f"Unsupported {source} skill evidence")


class SkillLists(Contract):
    resume_skills: list[Text]
    jd_skills: list[Text]


class GapResult(Contract):
    matched_skills: tuple[Text, ...]
    missing_skills: tuple[Text, ...]

    @model_validator(mode="after")
    def distinct_skills(self):
        labels = self.matched_skills + self.missing_skills
        if len(set(map(str.casefold, labels))) != len(labels):
            raise ValueError("Each required skill must occur exactly once")
        return self

    @computed_field
    @property
    def matched_count(self) -> int:
        return len(self.matched_skills)

    @computed_field
    @property
    def missing_count(self) -> int:
        return len(self.missing_skills)

    @computed_field
    @property
    def required_count(self) -> int:
        return self.matched_count + self.missing_count

    @computed_field
    @property
    def status(self) -> Literal["scored", "unscorable"]:
        return "scored" if self.required_count else "unscorable"

    @computed_field
    @property
    def coverage_percentage(self) -> float | None:
        if not self.required_count:
            return None
        return round(100 * self.matched_count / self.required_count, 2)


class InterviewQuestion(Contract):
    skill: Text
    question: Text


class PrepRequest(SkillLists):
    questions: list[InterviewQuestion]
