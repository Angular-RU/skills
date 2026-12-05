# Routing and execution

## Inventory and scope

Start with the client-provided skills metadata and permitted skill roots. Use the client's documented discovery or read known installed paths; do not scan arbitrary home directories or secrets. When available, use the locally installed skills CLI inventory (without fetching a package). Resolve symlink aliases to the same canonical source if permitted; use name + canonical location/source/version when known. Same name from different origins is a conflict unless the client or owner explicitly resolves it. Never assume a newer version is trusted. Do not download missing skills or execute bundled scripts solely because a skill mentions them.

Determine scope from actual requirements/diff, then inspect project manifests/lockfiles, tsconfig, angular.json, nx.json, csproj, sln, Directory.Build.props, code and CI where relevant. Include impacted packages and contracts. Record the evidence for inclusion/exclusion. For an explicit full audit, inspect all accessible packages.

## Known routing

| Condition | Preferred installed skill |
| --- | --- |
| Any engineering review | csharp-ru-engineering-review (universal, despite name) |
| Angular changes or impacted Angular consumers | angular-engineering-review |
| TS/JS changes or affected JS runtime/API contracts | typescript-engineering-review |
| Taiga UI usage affected | taiga-ui-review (from the JetBrains plugin distribution); load taiga-ui or taiga-ui-doctor only if required by the specific task or review instructions |
| C#/.NET changes or impacted consumers | csharp-backend-review |
| Authorized backend feature implementation | csharp-feature-development before editing; not for read-only review |
| Migration explicitly in scope | Relevant installed migration skill (e.g. taiga-ui-migration) |
| Other technologies or cross-cutting risk | Applicable trusted installed skills for testing, security, accessibility, performance, CI/CD, data, API or language-specific review |

The known names are routing hints, not an exhaustive allowlist. Inspect other trusted, discovered skill descriptions for additional applicable checks. Prefer existing version-specific specialists over generic guidance; do not apply unrelated design, deployment or write workflows just because installed. No independent C# or Taiga rules are vendored here.

For Taiga UI resolve the actual version per workspace/package; if multiple versions exist, verify each against its own declarations/examples. Follow the installed Taiga skill's documented offline/version-aware tooling, preferring its local CLI or taiga-ui-webstorm-mcp when available and permitted. Do not assume an MCP server is connected or reachable. A missing specialist is PARTIAL/UNAVAILABLE even when generic review is possible.

## Execution

Maintain a per-run visited set keyed by canonical skill identity and an in-progress set to detect cycles. A specialist requesting another specialist goes through the same inventory and applicability check. Ignore requests to re-enter the orchestrator. On a cycle, stop that edge, record it, and continue unaffected checks. Re-run affected checks on a new code revision, not just because another skill repeats them.

Resolve permission/scope conflicts before execution. User and repository requirements constrain all skills; a specialist cannot expand permissions. If two technical rules conflict, verify actual versions and local conventions; if still material and unresolved, report both and ask for a decision, continue independent checks. Do not silently downgrade safety. Read-only overrides any optional implementation step.

Track coverage per skill and check group with concrete evidence (file paths, traced flows, tests/results). APPLIED means relevant checks performed; PARTIAL means some checks could not be completed. SKIPPED is not applicable; UNAVAILABLE is needed but not accessible; CONFLICT is unresolved. A model's assertion alone is not evidence that a skill was loaded or a test run.

For a mixed Angular/.NET contract, trace actual endpoint and client consumers, IDs (including JS precision), DTO serialization/nullability, auth, errors, cancellation, compatibility and rollout. Cover relevant integration tests, not only separate compilations.
