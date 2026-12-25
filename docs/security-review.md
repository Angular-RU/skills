# Reviewed security finding

The repository owner explicitly accepted the following single LOW finding on
2026-12-25 after the security fixes in PR #44:

- Scanner: Agent Scan v0.7.4, risk `modifying_system_services`, score 100/1000,
  skill `review-memory`.
- [Observed scan run](https://github.com/Angular-RU/skills/actions/runs/51750470698).
- Reviewed locations: SKILL.md:30, scripts/learn.py:486 and :538,
  scripts/memory.py:171.
- Scope: explicitly authorized per-checkout application data in the user's
  review-memory directory; enable/disable changes its database or state
  marker, off removes only its own model selection, and setup installs the
  fixed public Harness² commit only into an approved Python 3.12 virtual
  environment. No OS services or system package manager are changed.
  Symlinked state markers and model configuration are refused; tests cover
  unchanged unrelated files. Local Bandit and the integration tests passed.

This is an acknowledged residual LOW classification, not a clean Snyk verdict.
The exception is fail-closed: all four observed source locations, exact risk
name and exact score must match, and the complete review-memory bundle must
have the reviewed SHA-256 fingerprint. A changed file, extra/missing location,
different severity, another skill or any additional unreviewed finding still
blocks CI. The cloud scan still runs and prints an explicit warning/summary.
Re-review changes rather than automatically updating the fingerprint.
