"""CPU only. Resolve a public revision once per run, then freeze it across shards."""
import argparse
import json
from pathlib import Path
import re
import subprocess
from urllib.request import urlopen

from . import full, sandbox

MODELS = {
    "qwen7": "Qwen2.5-Coder-7B-Instruct",
    "qwen3": "Qwen2.5-Coder-3B-Instruct",
    "deepseek": "DeepSeek-R1-Distill-Qwen-1.5B",
}


def model(key):
    return f"bartowski/{MODELS[key]}-GGUF"


def resolve(key):
    with urlopen("https://huggingface.co/api/models/" + model(key), timeout=30) as response:
        info = json.load(response)
    if not re.fullmatch("[a-f0-9]{40}", info["sha"]):
        raise ValueError("Invalid model revision")
    return info["sha"]


def load(key, revision):
    from huggingface_hub import hf_hub_download
    from llama_cpp import Llama
    path = hf_hub_download(model(key), MODELS[key] + "-Q4_K_M.gguf", revision=revision, token=False)
    llm = Llama(model_path=path, n_ctx=8192, n_threads=3, n_gpu_layers=0, verbose=False, seed=16)

    def complete(messages, limit=128):
        llm.reset()
        result = llm.create_chat_completion(messages=messages, max_tokens=limit, temperature=0, seed=16)
        return result["choices"][0]["message"]["content"], result["usage"]
    return complete


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("key", choices=MODELS)
    parser.add_argument("--official", type=Path)
    parser.add_argument("--revision")
    parser.add_argument("--shard", type=int, choices=range(full.SHARDS))
    parser.add_argument("--smoke", action="store_true")
    args = parser.parse_args()
    if args.official is None:
        print(resolve(args.key))
        return
    revision = args.revision or resolve(args.key)
    if not re.fullmatch("[a-f0-9]{40}", revision):
        raise ValueError("Expected a frozen revision")
    name = model(args.key)
    print(name, revision, flush=True)
    tasks, skills = full.inputs(args.official)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if args.smoke or args.shard is not None:
        subset = ([next(t for t in tasks if t["id"] == "search-race")] if args.smoke
                  else tasks[args.shard::full.SHARDS])
        report = full.run(subset, skills, load(args.key, revision), sandbox.image_id(), name)
        report.update(commit=commit, revision=revision)
        out = "smoke.json" if args.smoke else f"part-{args.shard}.json"
    else:
        parts = [json.loads(Path(f"parts/part-{i}.json").read_text()) for i in range(full.SHARDS)]
        report = full.collect(tasks, skills, parts, commit, name, revision)
        print(json.dumps(report["summary"]))
        out = "benchmark.json"
    Path(out).write_text(json.dumps(report, allow_nan=False))


if __name__ == "__main__":
    main()
