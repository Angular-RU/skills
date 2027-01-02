# Angular repair benchmark

100 authored reproductions on Angular 22.0.0 and RxJS 7.8.2. The cases cover forms, signals, dependency injection, HTTP and streams. No upstream incidents or private code. For each contract the original and a plausible wrong change must fail, and a reference change must pass. A thrown exception fails verification. The model selects one of three implementations. Only trusted fixture code runs. This measures recognition of a repair, not autonomous editing, native skill activation, template compilation or full application success.

From the repository root with Node 24.24 and Python 3.12:

```sh
(cd evals/angular && npm ci --ignore-scripts && npm test)
python3 -m unittest discover -s tests -p test_angular_compare.py
curl -fsSL https://raw.githubusercontent.com/angular/skills/292159b1144a3f7c33f682d5b73e8b6e3ccd97c5/angular-developer/SKILL.md -o /tmp/official.md
python3 -m evals.angular.compare /tmp/official.md --trials 3 > plan.jsonl
```

The runner verifies the official file digest. Record the local commit as well. Each task and trial has the same choice order across three fresh calls. Baseline has no skill. The other arms explicitly include just the official angular-developer or local angular-feature-development entry. Only the task contract and three shuffled, unlabeled candidates are sent; the original is not identified separately. Duplicate or incomplete candidate sets fail before model calls. No references, history, tests, expected outputs or answer index are sent. Each arm uses the same provider and model. Planning makes no model requests.

For an authorized public-data run with GROQ_API_KEY, append `--provider groq --model MODEL` before redirection. Gemini uses GEMINI_API_KEY and `--provider gemini --model MODEL`. Start with `--case search-race` and one trial (3 requests). Three full trials cost 450 requests. Never include private checkout data or expose credentials to PR jobs. Invalid responses count as failures. Blocked calls stop the comparison. Compare per-task results across arms, keeping repeats grouped by task. A uniform random choice among the three unlabeled options succeeds with probability 1/3. The summary counts are descriptive only.

## Generated repairs

Use a trusted revision of this repository on an ephemeral Linux Docker host. Install the locked dependencies as above, then run:

```sh
docker pull node:24.24.0-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202
python3 -m evals.angular.sandbox
python3 -m evals.angular.repair search-race --provider groq --model MODEL
```

The last command makes up to two provider calls using your configured key and may cost money. It sends the public task, imports, broken expression and local feature skill, then only the prior answer and a coarse failure code. Keep private changes out of these inputs. CI validation uses trusted controls without model credentials.

Each attempt creates a new read-only Angular microproject. The only editable unit is the default export in answer.ts. TypeScript checks it before Node runs the observation. The host compares bounded JSON against the expected value. No submitted code runs on the host. The container sees only its files and clean npm dependencies. It has no network, host credentials or Docker socket. Run only with a clean npm ci tree. The image ID is resolved once per run and included in traces.

The isolation contract is checked by `tests/test_sandbox.py`: the container runs as
non-root with a read-only root filesystem and read-only fixture/dependency mounts,
without inherited environment variables, network, capabilities or privilege
escalation. Memory, CPU, process count, file descriptors, output and wall time are
bounded. Repair traces keep only status, edit kind, token count, timing and a
SHA-256 of the candidate; fixture answers, probes and raw model output are not
recorded. The CI smoke run additionally attempts to modify `probe.ts`, checks the
network interface list and verifies missing dependencies block execution.

This tests library behavior, not full template builds or unrestricted repo edits. The observation is visible inside the sandbox. Code could spoof observations, so do not treat this as tamper-proof scoring. The model never sees the observation source, expected values or raw logs in its prompt.

## Matched repair calibration

Use `python3 -m evals.angular.calibration` from a small wrapper or import `compare` to compare two generated-repair snapshots from the same model, revision, suite and task set. The report lists per-task improvements and regressions. A missing, invalid, timed-out or output-limited attempt is rejected as incomplete; it is never treated as a successful repair. This is a calibration contract only: it does not call a model and does not create model evidence by itself.

## Adjudicated quality records

Validate external review records with `evals.angular.adjudication.validate`
before passing them to `quality.assess`. Every public task must have exactly
one independent reviewer, a non-empty evidence reference,
`evidence_kind: "generated-repair"`, and an explicit `tp`/`fp` decision.
Unit controls, missing traces and incomplete coverage fail closed. The
validator never calls a model and does not create model evidence.

## Historical replay controls

The frozen partition includes four minimized replays from pinned Angular commits: `2061fd8253882a46336aae8d73a79a1b176449e0` for reactive-form signal tracking, `f06b96d181b9584c0da9ccee4df95e1648b7b4e3` for prototype-shadowed `FormGroup` controls,  `1cea74f22d16ba5e448ce2c68c8a9acc7cfd410d` for routed incremental hydration, and `c0d88c37c983991236177a0337f5cab75054abf7` for `FormResetEvent` emission. The manifest records the public MIT source, file path, parent/fix SHAs and exact before/after fragments. Run `python3 -m evals.angular.historical` to execute all four dependency-free mutation-kill probes. The probes reproduce upstream contracts; they are not full Angular builds and are not model-quality evidence.
