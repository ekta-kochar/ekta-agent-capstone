"""Opt-in Langfuse Cloud configuration for the two public example pairs."""
import json
import os
import re
from pathlib import Path
from uuid import uuid4

from dotenv import dotenv_values
from langfuse import Langfuse
from langfuse.api import NotFoundError
from langfuse.langchain import CallbackHandler
from langfuse.model import TextPromptClient
from opentelemetry.sdk.trace import TracerProvider
from pydantic import BaseModel

from src.prompts import PROMPTS

ROOT = Path(__file__).resolve().parents[1]
STAGES = ("extract_skills", "score_gap", "generate_questions")
TAGS = ["skillalign", "public-samples"]
PUBLIC = {"Python", "SQL", "Java", "Tableau", "Docker", "Azure", "NLP", "Excel",
          "scored", "unscorable", "qwen3:4b", "phase5", *STAGES, *TAGS}
FIELDS = set("""resume_id jd_id document_id skill skills resume jd questions sheet
    resume_skills jd_skills matched_skills missing_skills matched_count missing_count
    required_count coverage_percentage status gap extraction filename langgraph_node
    langgraph_step phase model tags context_size""".split())


def sanitize(*, data):
    """Default deny. Never export free text, filenames, paths, evidence or messages."""
    if isinstance(data, BaseModel):
        data = data.model_dump()
    if isinstance(data, dict):
        if data.get("type") == "text" and isinstance(data.get("text"), str):
            try:
                block = json.loads(data["text"])
            except ValueError:
                return "[redacted]"
            if isinstance(block, dict) and ("matched_count" in block or "filename" in block):
                return sanitize(data=block)
            return "[redacted]"
        return {k: sanitize(data=v) for k, v in data.items() if k in FIELDS}
    if isinstance(data, (list, tuple)):
        return [sanitize(data=v) for v in data]
    if isinstance(data, str):
        if data in PUBLIC or re.fullmatch(r"(resume|jd)_0[12]", data):
            return data
        if re.fullmatch(r"prep_[a-f0-9]{32}\.json", data):
            return "prep_[redacted].json"
        return "[redacted]"
    if data is None or isinstance(data, (bool, int, float)):
        return data
    return "[redacted]"


class SafeHandler(CallbackHandler):
    # The SDK's general mask does not cover exception status messages.
    def _get_error_level_and_status_message(self, error):
        return "ERROR", "Workflow error (details withheld)"


def cloud_client():
    settings = {**dotenv_values(ROOT / ".env", interpolate=False), **os.environ}
    host = (settings.get("LANGFUSE_BASE_URL") or settings.get("LANGFUSE_HOST") or "").strip().rstrip("/")
    if host not in {"https://cloud.langfuse.com", "https://us.cloud.langfuse.com",
                    "https://jp.cloud.langfuse.com"}:
        raise ValueError("Set LANGFUSE_HOST to the regional Langfuse Cloud URL")
    public = settings.get("LANGFUSE_PUBLIC_KEY")
    secret = settings.get("LANGFUSE_SECRET_KEY")
    if not public or not secret:
        raise ValueError("Set both Langfuse project keys locally in .env")
    os.environ["LANGFUSE_MEDIA_UPLOAD_ENABLED"] = "false"
    return public, Langfuse(public_key=public, secret_key=secret, base_url=host,
                    mask=sanitize, tracer_provider=TracerProvider())


def sync_prompts(client):
    """Create missing labelled revisions only. Reject silent edits to a pinned label."""
    managed = {}
    for key, revisions in PROMPTS.items():
        name = f"skillalign-{key}"
        for revision, body in revisions.items():
            label = f"skillalign-{revision}"
            try:
                remote = TextPromptClient(client.api.prompts.get(name, label=label))
            except NotFoundError:
                remote = client.create_prompt(name=name, prompt=body, labels=[label],
                                              tags=["skillalign"], commit_message=revision)
            if remote.prompt != body:
                raise ValueError(f"Prompt mismatch for {name} {revision}")
            managed[key, revision] = remote
    return managed


class TraceSession:
    """Reuse one callback across sequential runs in one pseudonymous session."""
    def __init__(self, public_key, prompts, revision=None):
        self.handler = SafeHandler(public_key=public_key)
        self.session_id = f"skillalign-{uuid4().hex}"
        self.prompts = {
            "extract": prompts["extract", revision or "v3"],
            "questions": prompts["questions", revision or "v5"],
        }

    def config(self):
        return {"run_name": "SkillAlign", "callbacks": [self.handler], "tags": TAGS,
                "metadata": {"langfuse_session_id": self.session_id, "langfuse_tags": TAGS,
                             "phase": "phase5", "context_size": 8192}}
