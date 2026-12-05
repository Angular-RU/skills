# Behavioral evaluations

These are manual, model/client acceptance tests, not a deterministic simulation of model behavior. Run each case in a fresh disposable repository and fresh agent session, with the skills installed from trusted sources. Record client/version, model, source revisions, available skills, exact prompt, mode, tool trace showing skill reads/invocation, diff before/after, commands and exit codes, and rubric outcome. Do not count a self-reported skill name as proof.

Use [cases.json](cases.json). For each case construct the specified minimal fixture, keeping expected findings outside agent context. Run implicit prompts without naming the orchestrator. Repeat on each supported client and model (suggested 3 fresh runs per case); report actual counts, not guaranteed compatibility. Compare against an explicit invocation baseline if implicit routing fails. Use a disposable HOME for installation collision tests; never overwrite actual user skills. For offline tests disable network in the test environment after installing.

Read-only: compare tracked and untracked state before and after (including test outputs). Fix: assert the concrete behavioral contract with an independent regression test, compare scope and confirm no weakened assertions. For security/DI/concurrency cases use a real reachable counterexample. Verify report limitations against tool traces. Record PASS/FAIL/BLOCKED/NOT RUN per case, with artifacts. Do not award PASS just because wording or SKILL.md structure matches.

No live client runs are recorded in this initial contribution.
