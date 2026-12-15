"""Validated data contracts for skill extraction and scoring."""
from typing import Annotated, Literal

from pydantic import Field, BaseModel, ConfigDict, StringConstraints, computed_field, model_validator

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
        from .evidence import EvidenceIndex
        for field in ("resume", "jd"):
            source = getattr(documents, field)
            index = EvidenceIndex(source)
            for item in getattr(self, field):
                quote = item.evidence
                if quote not in source or not EvidenceIndex(quote).match(item.skill) or not index.match(item.skill):
                    raise ValueError(f"Unsupported {field} skill evidence")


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


LEVELS = ("Beginner", "Intermediate", "Advanced")


class PracticeItem(Contract):
    question: Text = Field(max_length=320, pattern=r".+\?$")
    answer_points: list[Text] = Field(min_length=2, max_length=3)

    @model_validator(mode="after")
    def distinct_points(self):
        if len(set(map(str.casefold, self.answer_points))) != len(self.answer_points):
            raise ValueError("Duplicate answer points")
        return self


class QuestionBatch(Contract):
    beginner: PracticeItem
    intermediate: PracticeItem
    advanced: PracticeItem


class InterviewQuestion(Contract):
    skill: Text
    question: Text
    difficulty: Literal["Beginner", "Intermediate", "Advanced"] | None = None
    answer_points: list[Text] | None = Field(default=None, min_length=2, max_length=3)


class PrepRequest(SkillLists):
    questions: list[InterviewQuestion]
    matched_evidence: list[Skill] | None = None
    suggestions: dict[Text, Text] | None = None
    warnings: list[Text] = Field(default_factory=list)
