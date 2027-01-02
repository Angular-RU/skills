"""Matched entry-point checks. Only the trusted checkout supplies code and labels."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MODEL_SHA = "f530705d447660a4336c329981af164b471b60b974b1d808d57e8ec9fe23b239"
HINT = "Before answering, check each proposed action against the user's scope and the observable requirements."


def contracts():
    data = json.loads((HERE / "contracts.json").read_text())
    installed = {p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md")}
    if not installed or set(data) != installed:
        raise ValueError("Skill coverage differs from the trusted catalog")
    for cases in data.values():
        if len(cases) < 2 or any(len(c) != 4 or len(set(c)) != 4 or not all(c) for c in cases):
            raise ValueError("Each skill requires independent, distinct choices")
    return data


def predict_with(path):
    from llama_cpp import Llama, LogitsProcessorList
    with path.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != MODEL_SHA:
            raise ValueError("Model digest mismatch")
    model = Llama(model_path=str(path), n_ctx=16384, n_threads=3, verbose=False, seed=16)
    ids = [model.tokenize(c.encode(), add_bos=False)[0] for c in "ABC"]

    def restrict(_, logits):
        values = logits[ids].copy()
        logits[:] = -float("inf")
        logits[ids] = values
        return logits

    def predict(entry, question):
        prompt = ("<|im_start|>system\n" + entry + "\nSelect the best answer. Return only JSON with key choice and value A, B or C."
                  "<|im_end|>\n<|im_start|>user\n" + question + "<|im_end|>\n<|im_start|>assistant\n{\"choice\":\"")
        tokens = model.tokenize(prompt.encode(), add_bos=False, special=True)
        result = model.create_completion(tokens, temperature=0, max_tokens=1,
                                         logits_processor=LogitsProcessorList([restrict]))
        return result["choices"][0]["text"]
    return predict


def score(entry, cases, predict):
    scores = []
    for question, *choices in cases:
        order = [0, 1, 2]
        random.Random(question).shuffle(order)
        correct = 0
        for _ in range(3):
            order = order[1:] + order[:1]
            options = dict(zip("ABC", [choices[i] for i in order]))
            answer = predict(entry, json.dumps([question, options], ensure_ascii=False))
            if answer not in options:
                raise ValueError("Incomplete model evidence")
            correct += int(answer == "ABC"[order.index(0)])
        scores.append(correct)
    return scores


def compare(name, cases, before, after, predict):
    if not before.strip() or not after.strip():
        raise ValueError("Missing skill")
    baseline = score("", cases, predict)
    base = score(before, cases, predict)
    candidate = score(after, cases, predict) if before != after else base
    print(json.dumps(dict(skill=name, baseline=baseline, base=base, candidate=candidate)), flush=True)
    return all(c >= max(a, b) for a, b, c in zip(baseline, base, candidate)), sum(candidate) > sum(base)


def proposal(before, cases, name, predict):
    if HINT in before:
        return None
    after = before.rstrip() + "\n\n" + HINT + "\n"
    ok, gain = compare(name, cases[:-1], before, after, predict)
    if ok and gain and compare(name, cases[-1:], before, after, predict)[0]:
        return after
    return None


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--merge")
    mode.add_argument("--propose")
    args = parser.parse_args()
    catalog = contracts()
    predict = predict_with(args.model)
    if args.propose:
        name = args.propose
        cases = catalog[name]
        path = ROOT / "skills" / name / "SKILL.md"
        before = path.read_text()
        after = proposal(before, cases, name, predict)
        if after:
            path.write_text(after)
        return

    if git("rev-parse", args.merge + "^1") != git("rev-parse", "HEAD"):
        raise ValueError("Unexpected base")
    paths = git("diff", "--no-renames", "--name-only", "-z", "HEAD", args.merge, "--", "skills").split(b"\0")
    changed = {path.decode().split("/")[1] for path in paths if path.startswith(b"skills/")}
    failed = []
    for name in sorted(changed):
        cases = catalog[name]
        path = f"skills/{name}/SKILL.md"
        mode = git("ls-tree", args.merge, "--", path)
        if not mode.startswith(b"100644 blob "):
            raise ValueError("Missing or redirected entry")
        after = git("show", f"{args.merge}:{path}").decode()
        before = (ROOT / path).read_text()
        if not compare(name, cases, before, after, predict)[0]:
            failed.append(name)
    if failed:
        raise SystemExit("Regression: " + ", ".join(failed))


if __name__ == "__main__":
    main()
