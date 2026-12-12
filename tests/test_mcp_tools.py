"""Real stdio integration checks plus local boundary tests."""
import asyncio
import json
import re

import pytest
from langchain_core.tools import ToolException

from src.agent import mcp_client as client
from src.agent import mcp_server as server

SKILLS = {"resume_skills": ["Python", "SQL", "Excel"],
          "jd_skills": ["Python", "SQL", "Docker"]}
SHEET = {**SKILLS, "questions": [
    {"skill": "Docker", "question": "How would you package a Python script in Docker?"}
]}


def test_filesystem_server():
    async def run():
        async with client._client().session("filesystem") as session:
            names = {t.name for t in (await session.list_tools()).tools}
            assert "read_text_file" in names
            assert not names.intersection({"write_file", "edit_file", "move_file"})
            outside = await session.call_tool("read_text_file", {"path": str(client.MANIFEST)})
            assert outside.isError

    asyncio.run(run())


def test_custom_server():
    async def run():
        async with client._client().session("skillalign") as session:
            names = {t.name for t in (await session.list_tools()).tools}
            assert names == {"compute_skill_overlap", "save_prep_sheet"}
            for args in [{}, {**SKILLS, "jd_skills": [" "]}, {**SKILLS, "resume_skills": [9]}]:
                assert (await session.call_tool("compute_skill_overlap", args)).isError
            for change in [{"filename": "../escape.json"}, {"coverage_percentage": 100},
                           {"questions": []}, {"questions": [{"skill": "R", "question": "Why?"}]},
                           {"questions": [{"skill": "Docker", "question": " "}]}]:
                result = await session.call_tool("save_prep_sheet", {"sheet": {**SHEET, **change}})
                assert result.isError
            empty = await session.call_tool("compute_skill_overlap", {**SKILLS, "jd_skills": []})
            assert empty.structuredContent["status"] == "unscorable"
            assert empty.structuredContent["coverage_percentage"] is None

    asyncio.run(run())


def test_three_agent_tools():
    async def run():
        async with client.agent_tools() as tools:
            assert set(tools) == {"read_text_file", "compute_skill_overlap", "save_prep_sheet"}
            read = tools["read_text_file"].ainvoke
            for group, doc in [("resumes", "resume_01"), ("job_descriptions", "jd_01")]:
                expected = (client.SAMPLES / group / f"{doc}.txt").read_text()
                assert await read({"document_id": doc}) == expected
            for doc in ["../README.md", "resumes/.gitkeep", "missing", "/etc/hosts"]:
                with pytest.raises(ToolException):
                    await read({"document_id": doc})
            score = tools["compute_skill_overlap"].ainvoke
            with pytest.raises(ToolException):
                await score({**SKILLS, "jd_skills": [" "]})
            gap = json.loads((await score(SKILLS))[0]["text"])
            assert gap["coverage_percentage"] == 66.67
            assert gap["matched_skills"] == ["Python", "SQL"]
            assert gap["missing_skills"] == ["Docker"]
            save = tools["save_prep_sheet"].ainvoke
            result = json.loads((await save({"sheet": SHEET}))[0]["text"])
            name = result["filename"]
            assert re.fullmatch(r"prep_[0-9a-f]{32}\.json", name)
            path = server.OUTPUT / name
            try:
                assert json.loads(path.read_text()) == {"gap": gap, "questions": SHEET["questions"]}
            finally:
                path.unlink()

    asyncio.run(run())


def test_manifest_restrictions(tmp_path, monkeypatch):
    folder = tmp_path / "resumes"
    folder.mkdir()
    other = tmp_path / "other.txt"
    other.write_text("unlisted")
    (folder / "link.txt").symlink_to(other)
    (folder / "file.pdf").write_text("unsupported")
    manifest = tmp_path / "manifest.json"
    monkeypatch.setattr(client, "MANIFEST", manifest)
    monkeypatch.setattr(client, "SAMPLES", tmp_path)
    for path in ["resumes/link.txt", "resumes/file.pdf", "resumes/../other.txt",
                 "resumes/missing.txt", str(other)]:
        manifest.write_text(json.dumps({"resumes": {"a": path}, "job_descriptions": {}}))
        with pytest.raises(ToolException):
            client._approved_path("a")


def test_output_collision_and_symlink(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "OUTPUT", tmp_path)
    key = server.uuid4()
    monkeypatch.setattr(server, "uuid4", lambda: key)
    name = server._write_sheet({"original": True})
    with pytest.raises(ValueError, match="already exists"):
        server._write_sheet({})
    assert json.loads((tmp_path / name).read_text()) == {"original": True}
    link = tmp_path / "redirect"
    link.symlink_to(tmp_path, target_is_directory=True)
    monkeypatch.setattr(server, "OUTPUT", link)
    with pytest.raises(OSError):
        server._write_sheet({})


def test_empty_sample_over_stdio(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    (root / "resumes").mkdir()
    (root / "resumes/blank.txt").write_text("  \n")
    manifest = root / "manifest.json"
    manifest.write_text(json.dumps({"resumes": {"blank": "resumes/blank.txt"},
                                    "job_descriptions": {}}))
    monkeypatch.setattr(client, "SAMPLES", root)
    monkeypatch.setattr(client, "MANIFEST", manifest)

    async def run():
        async with client.agent_tools() as tools:
            with pytest.raises(ToolException, match="Empty sample"):
                await tools["read_text_file"].ainvoke({"document_id": "blank"})

    asyncio.run(run())
