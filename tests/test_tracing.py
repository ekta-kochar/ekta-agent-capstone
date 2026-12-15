"""Local-only observability tests, independent of Cloud credentials."""
import json
from types import SimpleNamespace

import pytest
from langfuse.model import TextPromptClient

from src.config import PROMPTS, sanitize, sync_prompts
from src.prompts import DOCKER_HINT, QUESTIONS_V2


def test_allowlist():
    sensitive = "example-person@example.invalid"
    payload = {"sheet": {"resume_skills": ["Python", sensitive],
                         "questions": [{"skill": "Azure", "question": sensitive}]},
               "path": sensitive, "filename": "prep_" + "a"*32 + ".json",
               "extraction": {"resume": [{"skill": "SQL", "evidence": sensitive}]}}
    masked = sanitize(data=payload)
    assert sensitive not in json.dumps(masked)
    assert masked["filename"] == "prep_[redacted].json"
    assert masked["sheet"]["resume_skills"] == ["Python", "[redacted]"]
    assert masked["sheet"]["questions"] == [{"skill": "Azure"}]
    assert sanitize(data=sensitive) == "[redacted]"


def test_tool_output():
    block = {"type": "text", "text": '{"matched_count":2,"private":"hidden"}'}
    assert sanitize(data=[block]) == [{"matched_count": 2}]
    assert sanitize(data={"type": "text", "text": "private document"}) == "[redacted]"


def test_prompt_labels_and_drift():
    def get(name, label):
        key = name.split("-")[-1]
        revision = label.split("-")[-1]
        return SimpleNamespace(name=name, version=int(revision[-1]), config={},
                               labels=[label], tags=[], commit_message=None,
                               prompt=PROMPTS[key][revision])
    client = SimpleNamespace(api=SimpleNamespace(prompts=SimpleNamespace(get=get)))
    prompts = sync_prompts(client)
    assert len(prompts) == 8
    q = prompts["questions", "v2"]
    assert isinstance(q, TextPromptClient)
    assert q.compile(docker_hint="") == QUESTIONS_V2
    assert q.compile(docker_hint="\n" + DOCKER_HINT) == QUESTIONS_V2 + "\n" + DOCKER_HINT
    changed = get("skillalign-extract", "skillalign-v1")
    changed.prompt = "changed"
    client.api.prompts.get = lambda *args, **kwargs: changed
    with pytest.raises(ValueError, match="mismatch"):
        sync_prompts(client)
