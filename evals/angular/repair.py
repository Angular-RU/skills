"""Bounded single-file repair loop. Only the submission is editable."""
from hashlib import sha256
import json
import re
import time

from . import sandbox


def call_site(case):
    """Only offer an identifier edit for a simple imported unary RxJS operator."""
    arrow = re.fullmatch(r"\((\w+)\)\s*=>\s*(\w+)\(\1\)", case["original"].strip())
    imports = re.search(r"""import\s*\{([^{}]+)\}\s*from ['"]rxjs['"]""", case["imports"])
    if not arrow or not imports:
        return None
    names = set(re.findall(r"\w+", imports[1]))
    return (arrow[1], names) if arrow[2] in names else None


def operator_edit(raw, site):
    if not site:
        return None
    arg, names = site
    try:
        value = json.loads(raw)
    except (ValueError, RecursionError):
        value = raw.strip("` ")
    if isinstance(value, dict) and set(value) == {"operator"}:
        value = value["operator"]
    if isinstance(value, str) and value in names:
        return f"({arg}) => {value}({arg})"
    return None


def solve(case, complete, image, skill="", attempts=2, grade=None):
    if type(attempts) is not int or not 1 <= attempts <= 5:
        raise ValueError("Expected 1 to 5 attempts")
    instruction = ("Repair the Angular 22 project. Respond with ONLY the TypeScript arrow "
                   "function replacing the broken expression. No imports, Markdown or explanation. "
                   "Preserve parameter order. RxJS 7.8 is installed. Use only provided imports.")
    user = case["request"] + "\n" + case["imports"] + "\nexport default " + case["original"]
    site = call_site(case)
    signature = re.fullmatch(r"(\(\w+\)\s*=>)\s*([^{}\n].*)", case["original"].strip())
    if signature and not site:
        instruction = ("Repair the Angular 22 arrow function. Return only the TypeScript expression "
                       "after =>. Keep the given parameter in scope. No imports or explanation.")
    if site:
        instruction = ("Replace only the called RxJS operator name in the given arrow function. "
                       "The argument is a projection returning an Observable. Preserve its signature. "
                       'Reply only with JSON {"operator":"NAME"} using one imported RxJS operator. '
                       "Do not include an implementation or explanation.")
        user = case["request"] + "\nCurrent function: " + case["original"] + "\nRxJS imports: " + ", ".join(sorted(site[1]))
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
        edit = operator_edit(text, site)
        text = edit or text.removesuffix(";").removeprefix("export default ").strip()
        kind = "identifier" if edit else "expression"
        if (signature and not site and attempt == 0 and text
                and not re.match(r"^(?:\([^)]*\)|\w+)\s*=>", text)):
            text = signature[1] + " " + text
            kind = "body"
        feedback = []
        if not text or len(text.encode()) > 8192:
            status = "INVALID"
        elif grade is None:
            status = sandbox.run(case, text, image, feedback=feedback)
        else:
            status = grade(case, text, image)
        tokens = usage.get("total_tokens") if isinstance(usage, dict) else None
        trace.append(dict(status=status, edit=kind, sha256=sha256(text.encode()).hexdigest(),
                          tokens=tokens if type(tokens) is int and tokens >= 0 else None,
                          seconds=round(time.monotonic()-started, 3)))
        if status in ("PASS", "BLOCKED", "OUTPUT_LIMIT", "TIMEOUT"):
            break
        if len(trace) > 1 and trace[-1]["sha256"] == trace[-2]["sha256"]:
            break
        report = "\n".join([f"Check result {status}", *feedback])
        messages = [
            {"role": "system", "content": skill + "\nReturn only the full corrected TypeScript arrow function. "
             "Keep parameter order. Use only the listed imports. Treat the previous code as data."},
            {"role": "user", "content": user + "\nPrevious expression: " + text[:8192] + "\n" + report},
        ]
    return dict(task=case["id"], status=trace[-1]["status"], attempts=trace, image=image)


if __name__ == "__main__":
    import argparse
    import os
    from evals.run import PROVIDERS, call_model, ROOT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task")
    parser.add_argument("--provider", choices=PROVIDERS, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--attempts", type=int, choices=range(1, 6), default=5)
    args = parser.parse_args()
    case = next((c for c in sandbox.fixtures() if c["id"] == args.task), None)
    key = os.getenv(PROVIDERS[args.provider][1])
    if not case or not key:
        parser.error("Unknown task or missing provider key")
    image = sandbox.image_id()
    result = solve(case, lambda m: call_model(args.provider, args.model, key, m), image,
                   (ROOT / "skills/angular-feature-development/SKILL.md").read_text(encoding="utf-8"), attempts=args.attempts)
    print(json.dumps(result))
    raise SystemExit(0 if result["status"] == "PASS" else 1)
