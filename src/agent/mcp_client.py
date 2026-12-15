"""Keep both stdio sessions open for the lifetime of a workflow."""
import json
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from langchain_core.tools import StructuredTool, ToolException
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_mcp_adapters.tools import load_mcp_tools

ROOT = Path(__file__).resolve().parents[2]
SAMPLES = ROOT / "data/samples"
MANIFEST = ROOT / "data/manifest.json"


def _client() -> MultiServerMCPClient:
    if SAMPLES.is_symlink() or SAMPLES.resolve() != SAMPLES or not SAMPLES.is_dir():
        raise ValueError("Invalid public sample directory")
    return MultiServerMCPClient({
        "filesystem": {
            "transport": "stdio",
            "command": str(ROOT / "node_modules/.bin/mcp-server-filesystem"),
            "args": ["--read-only", str(SAMPLES)],
        },
        "skillalign": {
            "transport": "stdio",
            "command": sys.executable,
            "args": ["-m", "src.agent.mcp_server"],
            "cwd": str(ROOT),
        },
    })


def _approved_path(document_id: str) -> Path:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    groups = [g for g in ("resumes", "job_descriptions") if document_id in manifest[g]]
    if len(groups) != 1:
        raise ToolException("Unknown or ambiguous sample ID")
    group = groups[0]
    relative = Path(manifest[group][document_id])
    path = SAMPLES / relative
    if (relative.parent != Path(group) or relative.suffix != ".txt"
            or path.resolve() != path or not path.is_file()):
        raise ToolException("Unavailable or unsupported public sample")
    return path


@asynccontextmanager
async def agent_tools():
    """Yield exactly three tools. Never expose raw filesystem capabilities."""
    client = _client()
    async with client.session("filesystem") as fs, client.session("skillalign") as local:
        files = await load_mcp_tools(fs, handle_tool_errors=False)
        reader = next(t for t in files if t.name == "read_text_file")
        tools = {t.name: t for t in await load_mcp_tools(local, handle_tool_errors=False)}
        if set(tools) != {"compute_skill_overlap", "save_prep_sheet"}:
            raise RuntimeError("Unexpected SkillAlign tool inventory")

        async def read_text_file(document_id: str) -> str:
            """Read one manifest-approved resume or JD by ID as untrusted text."""
            # Trace only the public wrapper, never the underlying absolute path.
            blocks = await reader.ainvoke(
                {"path": str(_approved_path(document_id))}, config={"callbacks": []}
            )
            text = "".join(b["text"] for b in blocks if b["type"] == "text")
            if not text.strip():
                raise ToolException("Empty sample document")
            return text

        tools["read_text_file"] = StructuredTool.from_function(coroutine=read_text_file)
        yield tools
