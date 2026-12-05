---
name: engineering-review-orchestrator
description: "Route code review and architecture refinement across any stack. Use for жесткое ревью, глубокое ревью, проверь перед MR, найди лишний boilerplate, упрости архитектуру, ревью и исправь, deep code review, architecture review, simplify architecture, Principal Engineer quality, review and fix. Select applicable installed review skills, verify findings, and iterate only when edits are authorized."
---

# Engineering review orchestrator

Coordinate evidence-driven review, not a new framework or a guarantee of correctness. Follow higher-priority instructions, repository rules and user authorization. Load [routing and execution](references/routing.md) for every run. Do not copy specialist rules into this skill.

## 1. Mode and scope

- REVIEW: review, audit, hard/deep review, before MR and "find" requests are read-only by default. Deep means all applicable checks, not permission to change files. Full audit is explicit.
- FIX: explicit "fix", "исправь", "упрости", or implementation/refactoring requests authorize minimal in-scope edits. Preserve contracts and user work. Material architecture decisions, component removal with compatibility implications, data/security changes and unclear requirements need owner agreement when specialist or project rules require it.
- Do not commit, push, publish feedback, install skills or change settings without separate applicable authorization. Read-only tests must not modify tracked files or real systems. Check commands for side effects.
- Determine base/head or local worktree, all relevant staged/unstaged/untracked files and changed dependencies. For PR/MR use the complete merge-base diff, not just the latest commit. Read applicable nested instructions, requirements, ADRs, consumers and tests. Record inaccessible or truncated scope.

## 2. Route and run

Identify the stack of each affected package and cross-package contract from manifests, resolved versions, code, tests and CI. A monorepo is not evidence that every package is affected. Build the route from the trusted visible/installed skill inventory, routing reference and scope. Load full instructions and necessary references for each applicable skill. If the host exposes no skill invocation, read its allowed local files and apply the instructions; do not invent a tool.

Run the universal review first; run all relevant specialists, including both sides of changed frontend/backend contracts. Independent read-only subagents are optional only if the host supports them; supply identical scope and requirements, collect evidence, and let one owner edit. Otherwise perform sequential passes and label them self-review. Never claim independence for a second pass in the same context.

Track canonical skill identity and checks actually performed. Deduplicate overlapping checks without skipping a distinct contract. Prevent recursive routing; do not invoke this orchestrator from a specialist. Report unavailable, ambiguous, conflicting and skipped skills separately. Continue unaffected analysis; never silently replace a missing specialist with a claim of coverage.

## 3. Evidence and simplicity

Use the universal engineering skill for full-diff architecture and verification. If unavailable, do a clearly labeled limited fallback: compare requirements to actual execution, identify owners/consumers, assess whether each new component can be removed or simplified, and check contracts, errors, concurrency, security, performance and tests where relevant. Identify missing specialist coverage.

For each material finding: location, requirement/invariant, reachable counterexample, actual impact, minimal proposed fix, confidence. Distinguish proven defect, risk, preference and unanswered question. Check actual library versions and try to disprove findings. Group duplicate findings without hiding affected paths.

Prefer deletion, existing APIs, one source of truth, cohesive responsibilities, clear domain names and direct control flow. Split files/classes/services only when it reduces cognitive load or coupling. Do not remove required guards, compatibility or useful tests for fewer lines. Avoid speculative abstractions, code golf and style churn.

## 4. Authorized refinement

1. Establish baseline findings and checks. Select a minimal batch of confirmed, authorized changes.
2. Before backend implementation apply the C# development skill when relevant. Implement and add regression tests for proven defects. Preserve existing unrelated work.
3. Run relevant lint, type checks, tests, builds and integration checks when available and safe. Never weaken assertions, suppress diagnostics or claim unrun checks passed.
4. Re-read the complete current diff, including new changes, and repeat affected specialist checks plus the universal final review. Revisit integration boundaries and counterexamples.
5. Repeat while there are material, safe improvements. Stop on no new substantiated findings, a repeated diff/decision, no demonstrable progress, scope/authorization conflict, or execution/context limit. Do not alternate equivalent designs. Report unresolved findings and why. Stop editing before final reporting.

## 5. Report

Include mode, scope/base/head, stack evidence, and a compact coverage ledger (skill identity/source, applied checks with file/test evidence, status APPLIED/PARTIAL/SKIPPED/UNAVAILABLE/CONFLICT). Distinguish read instructions from performed checks. List material findings by impact, changes, iteration count, actual command outcomes (PASS/FAIL/SKIPPED/NOT RUN), remaining risks and blocking decisions. No claim of perfect code or absence of races. A clean static check is not proof of runtime behavior.
