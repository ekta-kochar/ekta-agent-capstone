"""Register only approved IDs and frozen skill labels. Never upload source files."""
import hashlib
import json
from pathlib import Path
from uuid import uuid5, NAMESPACE_URL

from src.config import ROOT, TraceSession, cloud_client, sync_prompts

HERE = Path(__file__).resolve().parent
NAME = "skillalign-benchmark-v1"


def cases():
    for line in (HERE / "frozen.sha256").read_text().splitlines():
        digest, path = line.split("  ")
        if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Frozen input changed: {path}")
    return json.loads((HERE / "dataset.json").read_text())


def connect():
    labels = cases()
    public, client = cloud_client()
    if not client.auth_check():
        raise RuntimeError("Langfuse authentication failed")
    client.create_dataset(name=NAME, description="SkillAlign frozen public and synthetic pairs")
    dataset = client.get_dataset(NAME)
    known = {item.id for item in dataset.items}
    for row in labels:
        uid = str(uuid5(NAMESPACE_URL, NAME + row["id"]))
        if uid not in known:
            client.create_dataset_item(dataset_name=NAME, id=uid, input=row["input"],
                                       expected_output=row["expected"],
                                       metadata={"case": row["id"], "scenario": row["scenario"]})
    dataset = client.get_dataset(NAME)
    items = {item.metadata["case"]: item for item in dataset.items}
    if len(items) != len(dataset.items) or len(items) != len(labels):
        raise ValueError("Unexpected dataset size")
    for case in labels:
        item = items[case["id"]]
        if item.input != case["input"] or item.expected_output != case["expected"]:
            raise ValueError("Cloud labels differ from frozen labels")
    return client, dataset, items, TraceSession(public, sync_prompts(client))
