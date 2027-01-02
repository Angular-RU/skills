# Angular repair benchmark

100 authored reproductions on Angular 22.0.0 and RxJS 7.8.2. The cases cover forms, signals, dependency injection, HTTP and streams. No private code. For each contract the original and a plausible wrong change must fail, and a reference change must pass. The model selects one of three implementations. Only trusted fixture code runs. This measures recognition of a repair, not autonomous editing, native skill activation, template compilation or full application success.

From the repository root with Node 24.24 and Python 3.12:

```sh
(cd evals/angular && npm ci --ignore-scripts && npm test)
python3 -m unittest discover -s tests -p test_angular_compare.py
```

The runner verifies the official file digest. Each task and trial has the same choice order across three fresh calls. Baseline has no skill. The other arms explicitly include just the official angular-developer or local angular-feature-development entry. Only the task contract and three shuffled, unlabeled candidates are sent; the original is not identified separately. No references, history, tests, expected outputs or answer index are sent. Duplicate or incomplete candidate sets fail before model calls.

## Generated repairs

Use a trusted revision of this repository on an ephemeral Linux Docker host. Install the locked dependencies as above, then run:

```sh
docker pull node:24.24.0-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202
python3 -m evals.angular.sandbox
```

This tests library behavior, not full template builds or unrestricted repo edits. The observation is visible inside the sandbox. Do not treat it as tamper-proof scoring.

## Matched repair calibration

Use `python3 -m evals.angular.calibration` to compare two generated-repair snapshots from the same model, revision, suite and task set. A missing, invalid, timed-out or output-limited attempt is rejected as incomplete; it is never treated as a successful repair. This is a calibration contract only: it does not call a model and does not create model evidence.

## Pull request gate

Changes to `skills/angular-feature-development/SKILL.md` trigger the required paired job. The trusted base grader runs the merged candidate, the base entry and an empty skill on the same pinned Qwen 1.5B model. Each task must match or beat both references separately on correct choices out of three, compilation and passing the Docker repair. Ties pass. Missing runs block the check. A gain on another task cannot compensate for a loss.

The gate rotates one shuffled order per task so each option occupies each position once. Standalone comparison runs retain their historical shuffle for reproducibility. Report their results separately. The gate covers explicit entry injection only.

## Historical replay controls

The frozen partition includes seven minimized replays from pinned public MIT commits:

- Angular reactive-form signal tracking: `2061fd8253882a46336aae8d73a79a1b176449e0`;
- Angular prototype-shadowed `FormGroup` controls: `f06b96d181b9584c0da9ccee4df95e1648b7b4e3`;
- Angular routed incremental hydration: `1cea74f22d16ba5e448ce2c68c8a9acc7cfd410d`;
- Angular `FormResetEvent` emission: `c0d88c37c983991236177a0337f5cab75054abf7`;
- Taiga UI Accordion accessibility: `9708ee4bf01e89fa84d4ceed3e26fcec7ec39c08`.

The manifest records each public source, path, parent/fix SHAs and exact before/after fragments. Run `python3 -m evals.angular.historical` to execute all seven dependency-free mutation-kill probes. These probes reproduce upstream contracts; they are not full upstream builds and are not model-quality evidence.

## Offline instruction screening

With the same CPU dependencies as the paired job, run `python -m evals.angular.tune` from the repository root. This compares two fixed hints, the current entry and no skill on 80 training tasks (960 calls). It proposes a hint only for a strict overall gain over the entry with no per-task loss against either reference. Lower total token use breaks accuracy ties. No skill is modified. Review the proposed wording and run the separate PR gate including the 20 held-out cases and generated repairs before adoption. Never feed held-out results back into hint selection.
