"""Three sequential nodes, with MCP sessions scoped to one run."""
import json
import os
import re
from itertools import zip_longest

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.tools import ToolException
from langchain_ollama import ChatOllama
from langgraph.graph import END, START, StateGraph
from pydantic import Field, ValidationError
from typing_extensions import TypedDict

from src.config import TraceSession
from src.documents import chunks
from langsmith import tracing_context
from src.prompts import DOCKER_HINT, EXTRACT_V3, QUESTIONS_V5
from .mcp_client import MANIFEST, agent_tools
from .schemas import (Contract, Documents, Extraction, GapResult, InterviewQuestion,
                      LEVELS, PracticeItem, QuestionBatch, PrepRequest, Skill, SkillLists, Text)
from .scoring import _key, ALIASES
from .evidence import EvidenceIndex
from .control import ACTIVE


class Inputs(Contract):
    resume_id: Text
    jd_id: Text


class Saved(Contract):
    filename: str = Field(pattern=r"^prep_[0-9a-f]{32}\.json$")


class State(TypedDict, total=False):
    resume_id: str
    jd_id: str
    extraction: Extraction
    skills: SkillLists
    gap: GapResult
    questions: list[InterviewQuestion]
    filename: str
    evidence: list[Skill]
    private_sheet: str


class WorkflowError(ValueError):
    """Public error without raw document text or model output."""


async def _ask(model: ChatOllama, prompt: str, data: dict, schema: type[Contract],
               managed=None):
    control = ACTIVE.get()
    if control is None:
        return await _request(model, prompt, data, schema, managed)
    key = (schema, prompt, json.dumps(data, sort_keys=True), id(managed))
    result = await control.invoke(key, lambda: _request(model, prompt, data, schema, managed))
    if result is None:
        raise WorkflowError(control.partial or "Interrupted")
    return result


async def _request(model, prompt, data, schema, managed):
    bound = model.bind(format=schema.model_json_schema())
    human = json.dumps(data, ensure_ascii=False)
    if managed is None:
        response = await bound.ainvoke([("system", prompt), ("human", human)])
    else:
        template = ChatPromptTemplate.from_messages([
            ("system", "{instructions}"), ("human", "{payload}")
        ]).with_config(metadata={"langfuse_prompt": managed})
        response = await (template | bound).ainvoke({"instructions": prompt, "payload": human})
    meta = response.response_metadata
    if meta.get("done_reason") == "length" or meta.get("done") is False or (
            meta.get("prompt_eval_count", 0) + meta.get("eval_count", 0) >= 8192):
        raise WorkflowError("Model response exceeded its token limit")
    try:
        if schema is QuestionBatch:
            # Validate questions individually so one invalid item cannot erase its neighbours.
            return json.loads(response.content)
        return schema.model_validate_json(response.content)
    except (ValueError, TypeError):
        raise WorkflowError(f"Invalid structured {schema.__name__} output") from None


async def extract_documents(model, docs, managed=None):
    """Pair chunks in order. Never repeat the shorter document or truncate the longer one."""
    prompt = managed.compile() if managed else EXTRACT_V3
    found = {"resume": {}, "jd": {}}
    for cv, jd in zip_longest(chunks(docs.resume, 1700), chunks(docs.jd, 1700), fillvalue=""):
        pair = {"resume": cv, "jd": jd}
        result = await _ask(model, prompt, pair, Extraction, managed)
        # Recover only a bare JD label with inserted punctuation between words.
        # Never use the generated quotation as evidence or guess between occurrences.
        for i, item in enumerate(result.jd):
            if (item.evidence != item.skill and item.evidence not in jd and
                    re.sub(r"(?<=\w)[,:;](?=\s)", "", item.evidence) == item.skill):
                hits = [hit for hit, _, _ in EvidenceIndex(jd).occurrences(item.skill)]
                if len(hits) == 1:
                    result.jd[i] = item.model_copy(update={"evidence": hits[0].evidence})
        result.check_evidence(docs)
        for field in found:
            for item in getattr(result, field):
                found[field].setdefault(item.skill.casefold(), item)
    return Extraction(**{k: list(v.values()) for k,v in found.items()})


async def interview(model, gap, managed=None):
    targets = gap.missing_skills or gap.matched_skills
    if not targets:
        return [], []
    assigned = {level.lower(): targets[i % len(targets)] for i,level in enumerate(LEVELS)}
    request = {"skills": assigned, "focus": "gap" if gap.missing_skills else "demonstrated"}
    if any(s.casefold() == "docker" for s in gap.missing_skills[:3]):
        request["task_hint"] = DOCKER_HINT
    prompt = managed.compile() if managed else QUESTIONS_V5
    try:
        batch = await _ask(model, prompt, request, QuestionBatch, managed)
    except WorkflowError as exc:
        if ACTIVE.get() and ACTIVE.get().stopped():
            raise
        return [], [f"Interview preparation unavailable. {exc}"]
    questions = []
    for level in LEVELS:
        skill = assigned[level.lower()]
        try:
            item = PracticeItem.model_validate(batch.get(level.lower()) if isinstance(batch, dict) else None)
        except ValidationError:
            continue
        index = EvidenceIndex(item.question)
        variants = [skill, _key(skill)] + [a for a,b in ALIASES.items() if b == _key(skill)]
        if not any(index.match(v) for v in variants):
            continue
        if any(q.question.casefold() == item.question.casefold() for q in questions):
            continue
        questions.append(InterviewQuestion(skill=skill, difficulty=level, **item.model_dump()))
    warnings = []
    if len(questions) < 3:
        warnings.append(f"Only {len(questions)} of 3 questions passed validation.")
    return questions, warnings


def build_graph(tools, model, trace=None, *, private_docs=None):
    if private_docs is not None and trace is not None:
        raise WorkflowError("Personal documents cannot be traced.")
    prompts = trace.prompts if trace else {}

    async def extract_skills(state: State):
        docs = private_docs
        if docs is None:
            read = tools["read_text_file"].ainvoke
            docs = Documents(resume=await read({"document_id": state["resume_id"]}),
                             jd=await read({"document_id": state["jd_id"]}))
        extraction = await extract_documents(model, docs, prompts.get("extract"))
        if extraction.jd and not extraction.resume:
            raise WorkflowError("No CV skills were extracted. Score withheld. Check the CV preview and retry.")
        evidence = [
            Skill(skill=item.skill, evidence=next(
                (line for line in docs.resume.splitlines() if item.evidence in line), item.evidence
            )) for item in extraction.resume
        ]
        return {"extraction": extraction, "evidence": evidence, "skills": SkillLists(
            resume_skills=[s.skill for s in extraction.resume],
            jd_skills=[s.skill for s in extraction.jd],
        )}

    async def score_gap(state: State):
        blocks = await tools["compute_skill_overlap"].ainvoke(state["skills"].model_dump())
        data = json.loads(blocks[0]["text"])
        gap = GapResult.model_validate_json(json.dumps({
            key: data[key] for key in ("matched_skills", "missing_skills")
        }))
        if gap.model_dump(mode="json") != data:
            raise WorkflowError("Inconsistent MCP score")
        return {"gap": gap}

    async def generate_questions(state: State):
        gap = state["gap"]
        questions, warnings = await interview(model, gap, prompts.get("questions"))
        suggestions = {q.skill: f"Practise {q.skill} on a small example and verify the result."
                       for q in questions}
        evidence = [Skill(skill=s, evidence=next(
            e.evidence for e in state["evidence"] if _key(e.skill) == _key(s)
        )) for s in gap.matched_skills]
        sheet = PrepRequest(**state["skills"].model_dump(), questions=questions,
                            matched_evidence=evidence, warnings=warnings, suggestions=suggestions)
        private = private_docs is not None
        blocks = await tools["save_prep_sheet"].ainvoke(
            {"sheet": sheet.model_dump(), "memory_only": private})
        if private:
            return {"questions": questions, "filename": "skillalign.json",
                    "private_sheet": json.loads(blocks[0]["text"])["content"]}
        saved = Saved.model_validate_json(blocks[0]["text"])
        return {"questions": questions, "filename": saved.filename}

    graph = StateGraph(State)
    graph.add_node(extract_skills)
    graph.add_node(score_gap)
    graph.add_node(generate_questions)
    graph.add_edge(START, "extract_skills")
    graph.add_edge("extract_skills", "score_gap")
    graph.add_edge("score_gap", "generate_questions")
    graph.add_edge("generate_questions", END)
    return graph.compile().with_config(recursion_limit=6)


async def run_workflow(resume_id: str, jd_id: str, *, trace: TraceSession | None = None,
                       observer: BaseCallbackHandler | None = None) -> State:
    try:
        inputs = Inputs(resume_id=resume_id, jd_id=jd_id)
    except ValidationError:
        raise WorkflowError("Nonempty resume and JD IDs required") from None
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if inputs.resume_id not in manifest["resumes"] or inputs.jd_id not in manifest["job_descriptions"]:
        raise WorkflowError("Expected an approved resume ID and JD ID")
    model = ChatOllama(model=os.getenv("OLLAMA_MODEL", "qwen3:4b"),
                       base_url=os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"),
                       num_ctx=8192, reasoning=False, temperature=0, seed=42, num_predict=2048,
                       client_kwargs={"timeout": 180})
    async with agent_tools() as tools:
        # Raise after session cleanup to avoid wrapping a node error in an ExceptionGroup.
        try:
            flow = build_graph(tools, model, trace)
            config = trace.config() if trace else {}
            if observer:
                config.setdefault("callbacks", []).append(observer)
            return await flow.ainvoke(inputs.model_dump(), config=config)
        except WorkflowError as exc:
            error = str(exc)
        except ToolException as exc:
            error = "Empty sample document" if str(exc) == "Empty sample document" else "MCP tool failed"
        except ValidationError:
            error = "Empty document or invalid workflow data"
        except ValueError:
            error = "Invalid evidence or tool output"
        except Exception as exc:
            error = f"Workflow failed ({type(exc).__name__}). Check Ollama and MCP services."
    raise WorkflowError(error)


async def run_private(docs: Documents, observer: BaseCallbackHandler) -> State:
    """Fixed loopback, no remote callbacks and no persistent report."""
    with tracing_context(enabled=False):
        model = ChatOllama(model="qwen3:4b", base_url="http://127.0.0.1:11434",
                           num_ctx=8192, reasoning=False, temperature=0, seed=42, num_predict=2048,
                           client_kwargs={"timeout": 180, "trust_env": False})
        async with agent_tools() as tools:
            try:
                flow = build_graph(tools, model, private_docs=docs)
                return await flow.ainvoke({"resume_id": "private", "jd_id": "private"},
                                          config={"callbacks": [observer]})
            except WorkflowError as exc:
                message = str(exc)
            except ValueError:
                message = "Check the previews. Skill evidence could not be verified. Score withheld."
            except Exception:
                message = "Local analysis failed. Check Ollama and the MCP servers."
    raise WorkflowError(message)
