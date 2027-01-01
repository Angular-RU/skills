"""Small CPU smoke benchmark, no paid API and no provider fallback."""
import json
from pathlib import Path
import subprocess
import time

from . import repair, sandbox
from .compare import OFFICIAL, ROOT, digest, evaluate, plan

MODEL = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
REVISION = "2e1fd397ee46e1388853d2af2c993145b0f1098a"


def load():
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    torch.set_num_threads(3)
    tokenizer = AutoTokenizer.from_pretrained(MODEL, revision=REVISION, trust_remote_code=False)
    model = AutoModelForCausalLM.from_pretrained(MODEL, revision=REVISION, use_safetensors=True,
                                               trust_remote_code=False, dtype=torch.float32)
    model.eval()

    @torch.inference_mode()
    def complete(messages, limit=128):
        inputs = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True,
                                               return_tensors="pt", return_dict=True)
        count = inputs["input_ids"].shape[-1]
        if count > 8192:
            raise ValueError("Prompt exceeds smoke budget")
        output = model.generate(**inputs, do_sample=False, max_new_tokens=limit,
                                pad_token_id=tokenizer.eos_token_id)
        generated = output[0, count:]
        return tokenizer.decode(generated, skip_special_tokens=True), {
            "prompt_tokens": count, "total_tokens": count + len(generated)}
    return complete


def benchmark(task, skills, complete, image):
    rows = []
    for row, messages, expected in plan([task], skills, 1):
        started = time.monotonic()
        result = evaluate(messages, expected, lambda m: complete(m, 32))
        if result["status"] == "BLOCKED":
            raise RuntimeError("Incomplete comparison")
        rows.append(dict(row, **result, seconds=round(time.monotonic()-started, 2)))
    result = repair.solve(task, complete, image, skills["angular-ru"])
    if result["status"] == "BLOCKED":
        raise RuntimeError("Repair infrastructure unavailable")
    return {"model": MODEL, "revision": REVISION, "selection": rows, "repair": result}


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("official", type=Path)
    parser.add_argument("--task", default="search-race")
    parser.add_argument("--extra-repair", help="Run one additional public repair without selection")
    args = parser.parse_args()
    official = args.official.read_text(encoding="utf-8")
    if digest(official) != OFFICIAL:
        raise ValueError("Unexpected official instructions")
    skills = {"baseline": "", "angular": official,
              "angular-ru": (ROOT / "skills/angular-feature-development/SKILL.md").read_text(encoding="utf-8")}
    fixtures = {t["id"]: t for t in sandbox.fixtures()}
    if args.extra_repair and (args.extra_repair not in fixtures or args.extra_repair == args.task):
        parser.error("Expected a different public fixture")
    task = fixtures[args.task]
    choices = json.loads(subprocess.check_output(["node", "verify.ts", "--json"], cwd=sandbox.HERE))
    task.update(next(t for t in choices if t["id"] == args.task))
    image = sandbox.image_id()
    complete = load()
    report = benchmark(task, skills, complete, image)
    if args.extra_repair:
        extra = repair.solve(fixtures[args.extra_repair], complete, image, skills["angular-ru"])
        if extra["status"] == "BLOCKED":
            raise RuntimeError("Extra repair infrastructure unavailable")
        report["extra_repair"] = extra
    report["commit"] = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    Path("smoke.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report), flush=True)


if __name__ == "__main__":
    main()
