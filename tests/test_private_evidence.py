"""Local regression checks. No private fixtures, model or credentials required."""

import pytest

from src.agent.evidence import EvidenceIndex


@pytest.mark.parametrize("source,reported,quote", [
    ("I designed Power\u00a0 BI reports.", "power bi", "Power\u00a0 BI"),
    ("We use scikit‑learn daily.", "scikit-learn", "scikit‑learn"),
    ("Experience with Py-\nthon scripts.", "Python", "Py-\nthon"),
    ("Production scikit-\nlearn models", "scikit-learn", "scikit-\nlearn"),
    ("Ofﬁce and ＳＱＬ", "Office", "Ofﬁce"),
    ("Ofﬁce and ＳＱＬ", "SQL", "ＳＱＬ"),
    ("Django and Post\u00adgreSQL", "postgresql", "Post\u00adgreSQL"),
    ("Cafe\u0301 analytics", "Café", "Cafe\u0301"),
    ("Machine\nLearning projects", "machine learning", "Machine\nLearning"),
])
def test_original_quote(source, reported, quote):
    assert EvidenceIndex(source).match(reported).evidence == quote


@pytest.mark.parametrize("text,skill", [
    ("JavaScript", "Java"), ("C++", "C"), ("C#", "C"), ("C++", "C#"),
    ("MySQL", "SQL"), ("I have never used Docker", "Docker"),
    ("Python and pandas", "PyTorch"), ("SQL", "x"*101),
])
def test_unsupported(text, skill):
    assert EvidenceIndex(text).match(skill) is None
