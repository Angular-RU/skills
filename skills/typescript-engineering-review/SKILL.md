---
name: typescript-engineering-review
description: "Review TypeScript and JavaScript changes for runtime correctness, type safety, API contracts, module boundaries, async behavior, naming, complexity and tests, including non-Angular libraries."
---

# TypeScript and JavaScript engineering review

Read actual tsconfig, package exports, dependency versions, runtime targets and consumers. Review by default; edit only with authorization. Use universal review for cross-language architecture and Angular specialist for Angular lifecycle/DI.

- Type and runtime boundaries: check unknown external data, nullability, unions, exhaustiveness, unsafe casts, any and assertions. Static types do not validate JSON at runtime. Avoid adding schemas or wrappers without a concrete boundary risk.
- Contracts: check public types, export maps, declaration generation, ESM/CJS and runtime/browser/SSR compatibility where relevant. Trace consumer behavior; changes that compile may still break APIs.
- Simplicity: use domain names, direct control flow, inference when clear, native APIs and cohesive modules. Remove needless mapping, delegation, configuration and duplicated state only with evidence. Do not enforce arbitrary file or method lengths.
- Async: trace ownership of promises, errors, timers, event listeners, cancellation and ordering. Test rejected and overlapping operations, late writes and cleanup. Do not confuse ignoring a promise with canceling it.
- Data: verify identity, equality, mutation, sorting, dates/timezones, numeric precision, empty/invalid input and boundary serialization as applicable. Preserve semantics when replacing loops or data structures.
- Verification: inspect actual assertions, mocks and fixtures; test a reachable counterexample, not implementation details. Run project's typecheck/lint/tests/build as safe. Separate compiler evidence from runtime evidence.

Report actionable findings with paths, reachable examples, confidence and minimal fix; distinguish unavailable checks and preferences from confirmed defects.
