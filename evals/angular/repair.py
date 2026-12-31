"""Bounded single-file repair loop. Only the submission is editable."""
from hashlib import sha256
import json
import time

from . import sandbox


def solve(case, complete, image, skill="", attempts=2, grade=sandbox.run):
    if attempts not in (1, 2):
        raise ValueError("Expected one or two attempts")
    instruction = ("Repair the Angular 22 project. Respond with ONLY the TypeScript arrow "
                   "function replacing the broken expression. No imports, Markdown or explanation. "
                   "Preserve parameter order. RxJS 7.8 is installed. Use only provided imports.")
    user = case["request"] + "\n" + case["imports"] + "\nexport default " + case["original"]
    messages = [{"role": "system", "content": skill + "\n" + instruction},
                {"role": "user", "content": user}]
    trace = []
    for attempt in range(attempts):
        started = time.monotonic()
        try:
            answer, usage = complete(list(messages))
        except (RuntimeError, ValueError, OSError, KeyError, TypeError, IndexError):
            trace.append(dict(status="BLOCKED"))
            break
        text = answer.strip() if isinstance(answer, str) else ""
        if text.startswith(("```ts\n", "```typescript\n", "```\n")) and text.endswith("```"):
            text = text.split("\n", 1)[1][:-3].strip()
        text = text.removesuffix(";").strip()
        status = grade(case, text, image) if text and len(text.encode()) <= 8192 else "INVALID"
        trace.append(dict(status=status, sha256=sha256(text.encode()).hexdigest(),
                          tokens=usage.get("total_tokens") if isinstance(usage, dict) else None,
                          seconds=round(time.monotonic()-started, 3)))
        if status in ("PASS", "BLOCKED", "OUTPUT_LIMIT", "TIMEOUT"):
            break
        messages.extend([{"role": "assistant", "content": text[:8192]},
                         {"role": "user", "content": f"Check result {status}. Return a corrected expression."}])
    return dict(task=case["id"], status=trace[-1]["status"], attempts=trace, image=image)


if __name__ == "__main__":
    import argparse
    import os
    from evals.run import PROVIDERS, call_model, ROOT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task")
    parser.add_argument("--provider", choices=PROVIDERS, required=True)
    parser.add_argument("--model", required=True)
    args = parser.parse_args()
    case = next((c for c in sandbox.fixtures() if c["id"] == args.task), None)
    key = os.getenv(PROVIDERS[args.provider][1])
    if not case or not key:
        parser.error("Unknown task or missing provider key")
    image = sandbox.image_id()
    result = solve(case, lambda m: call_model(args.provider, args.model, key, m), image,
                   (ROOT / "skills/angular-feature-development/SKILL.md").read_text(encoding="utf-8"))
    print(json.dumps(result))
    raise SystemExit(0 if result["status"] == "PASS" else 1)
