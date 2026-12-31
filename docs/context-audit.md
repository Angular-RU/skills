# Skill context audit

Baseline `11f4bb6f0a4f97295e17fe3be54bf95f2ba7f9c0`. Counts use o200k_base with js-tiktoken 1.0.21, including front matter. All 11 entry points keep their names and descriptions.

| Skill | Before | Entry | Reduction | Sample route | Route reduction | Additional pages |
|---|---:|---:|---:|---:|---:|---|
| agent-workflow-orchestrator | 2030 | 548 | 73.0% | 1226 | 39.6% | launch+invocation |
| angular-engineering-review | 3812 | 799 | 79.0% | 1571 | 58.8% | reactivity |
| angular-feature-development | 3044 | 888 | 70.8% | 1819 | 40.2% | forms+verification |
| angular-typescript-refactoring | 2603 | 1119 | 57.0% | 2003 | 23.1% | scope+changes |
| engineering-review-orchestrator | 4287 | 1444 | 66.3% | 3130 | 27.0% | routing+proof+report |
| execution-harness | 1226 | 397 | 67.6% | 758 | 38.2% | run |
| leave-message | 2919 | 1205 | 58.7% | 1421 | 51.3% | reply |
| review-memory | 8720 | 953 | 89.1% | 1391 | 84.0% | learning |
| splincode-review | 1599 | 564 | 64.7% | 962 | 39.8% | dispatch |
| sprint-retrospective | 1473 | 423 | 71.3% | 899 | 39.0% | workflow |
| typescript-engineering-review | 2136 | 736 | 65.5% | 1100 | 48.5% | types |

Entry total 33,849 → 9,076 tokens (73.2% reduction). One illustrative route per skill totals 16,280 (51.9% reduction). The route mix weights long skills heavily. Only three of eleven sample routes save at least half individually. Loading all root Markdown now costs 35,795 tokens, up 5.7%. Avoid eager loading.

The examples model new top-level pages only. Previously shared references, prompts, tool output, other skills, optional training, cache and generated tokens are excluded. The official angular-developer entry at `292159b1144a3f7c33f682d5b73e8b6e3ccd97c5` measures 2,698 tokens. Angular-RU feature development measures 3,044 before, 888 now, 1,819 with forms and verification. These are input sizes, not model scores.

## Reproduction

Use Node 24 and dependencies from the Angular benchmark in #28. For a standalone checkout copy audit.ts to a temporary folder with js-tiktoken@1.0.21 installed and run it from there with the same arguments. Run from the repository root. The last argument is optional.

```sh
base=$(mktemp -d)
git archive 11f4bb6f0a4f97295e17fe3be54bf95f2ba7f9c0 skills | tar -x -C "$base"
node evals/angular/audit.ts "$base/skills" skills /tmp/official.md
```

## Release criteria

Keep this change in review until #23 has paired native task traces on the same models. Compare median and p95 actual input, all newly loaded pages, activation, hidden tests, review misses, false positives and style violations. Include full-stack and training-heavy paths. Preserve all safety checks. Missing trials cannot establish equivalence. Reconcile concurrent changes to memory and forms instructions before merging.
