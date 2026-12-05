---
name: angular-engineering-review
description: "Review Angular frontend changes, templates, dependency injection, Signals, RxJS, typed forms, HTML/CSS, accessibility, SSR/hydration and component contracts. Use for Angular-specific architecture or regression review; complement universal and TypeScript review rather than replacing them."
---

# Angular engineering review

Read repository conventions, resolved Angular/RxJS versions and affected components, templates, services, consumers and tests. Review only by default; edits require authorization. Apply checks where relevant, provide file/line evidence, and distinguish unverified hypotheses.

- Architecture: locate the owner of state, IO and lifecycle. Find duplicate sources of truth, service/component wrappers without responsibilities, manually synchronized state and unnecessary subscriptions. Prefer direct framework APIs supported by the installed version, not migration for fashion.
- DI: trace actual provider scopes, hierarchy, multi/override providers, injection timing, transitive consumers and destruction. Test composition, not just isolated classes.
- Reactive behavior: trace cold/hot subscriptions, sharing/reset behavior, cancellation, errors and completion. Verify concurrent requests, stale results, teardown, role/context changes and actual flattening operator semantics. A retry on a derived observable cannot protect a separately exposed source. Verify Signals dependencies, equality, effects and interop; avoid effects as unnecessary state propagation.
- Templates: check standalone imports or module declarations, selectors, binding contracts, pipes, nullability and strictTemplates. An unknown static attribute can compile without attaching a directive. Verify declarations and actual rendering/attachment; compilation alone is insufficient. Verify control flow, track identity, event propagation and template accessibility.
- Forms: check typed controls, null/reset behavior, disabled values, validation, CVA touch/change/disabled contracts, async validators and submission behavior. Avoid redundant form/state synchronization.
- HTML/CSS: prefer native semantic controls, platform layout and project tokens. Check keyboard navigation, focus restoration, overlays, accessible names, invalid nesting, responsive layout, cascade and specificity. Don't add JS for CSS-solvable behavior without evidence.
- UI libraries: use version-matched docs/declarations and installed specialist skills where available. Do not infer imports or composition from appearance. For Taiga UI route to its existing review skill, not generic guesses.
- SSR/hydration: inspect DOM globals, browser-only APIs, deterministic render, platform boundaries and cleanup if applicable. Check actual server rendering and browser behavior when possible.
- Tests: identify counterexamples for observable contracts, including async races, focus/keyboard, forms and rendering. Run relevant compile/template checks, unit and integration/E2E tests where safe. Report gaps, especially disabled schemas, any or shallow mocks masking defects.

Conclude with confirmed findings, smallest safe fix, actual checks and unresolved evidence. No automatic broad rewrite.
