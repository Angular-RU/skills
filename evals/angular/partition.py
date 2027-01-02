"""Validate the frozen held-out partition and public replay controls."""
import argparse
import json
import subprocess
from pathlib import Path

from . import historical

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / "partition.json"


def load():
    data = json.loads(MANIFEST.read_text())
    if data.get("schema") != "angular-repair-partition/v1":
        raise ValueError("Unsupported partition schema")
    train = data.get("train")
    held_out = data.get("held_out")
    if not isinstance(train, list) or not isinstance(held_out, list):
        raise ValueError("Partition must contain train and held_out arrays")
    if len(train) != 80 or len(held_out) != 20:
        raise ValueError("Expected an 80/20 partition")
    if len(set(train + held_out)) != 100 or set(train) & set(held_out):
        raise ValueError("Partition IDs must be unique and disjoint")
    replays = data.get("historical_replays")
    if not isinstance(replays, list) or not replays:
        raise ValueError("At least one historical replay is required")
    if any(not isinstance(item, str) or not item for item in replays):
        raise ValueError("Historical replay IDs must be non-empty strings")
    manifest_ids = {entry["id"] for entry in historical.load()["entries"]}
    if set(replays) != manifest_ids:
        raise ValueError("Partition replay IDs differ from the pinned replay manifest")
    return data


def verify_mutation_kill():
    data = load()
    raw = subprocess.check_output(["node", "verify.ts", "--json"], cwd=HERE, text=True)
    rows = json.loads(raw)
    ids = [row.get("id") for row in rows]
    expected = data["train"] + data["held_out"]
    if ids != expected:
        raise ValueError("Verifier order differs from frozen partition")
    if len(rows) != 100 or len({row["id"] for row in rows}) != 100:
        raise ValueError("Verifier did not cover all public tasks")
    replay = historical.verify()
    return {
        "tasks": 100,
        "reference_repairs": 100 + replay["reference_repairs"],
        "mutations_killed": 100 + replay["mutations_killed"],
        "historical_replays": replay["replays"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    load()
    result = (
        verify_mutation_kill()
        if args.verify
        else {"train": 80, "held_out": 20, "historical_replays": len(historical.load()["entries"])}
    )
    print(json.dumps(result, sort_keys=True))
