# Skill context audit

Baseline `4ee76968be8aff6278739e435cc578814d87d2d0`. Counts use o200k_base with js-tiktoken 1.0.21, including front matter. All 11 entry points keep their names and descriptions.

| Skill                           | Before | Entry | Reduction | Sample route | Route reduction | Additional pages     |
| ------------------------------- | -----: | ----: | --------: | -----------: | --------------: | -------------------- |
| agent-workflow-orchestrator     |   2030 |   548 |     73.0% |         1226 |           39.6% | launch+invocation    |
| angular-engineering-review      |   3912 |   799 |     79.6% |         1571 |           59.8% | reactivity           |
| angular-feature-development     |   3127 |   888 |     71.6% |         1902 |           39.2% | forms+verification   |
| angular-typescript-refactoring  |   2603 |  1119 |     57.0% |         2003 |           23.1% | scope+changes        |
| engineering-review-orchestrator |   4287 |  1444 |     66.3% |         3130 |           27.0% | routing+proof+report |
| execution-harness               |   1226 |   397 |     67.6% |          758 |           38.2% | run                  |
| leave-message                   |   2919 |  1205 |     58.7% |         1421 |           51.3% | reply                |
| review-memory                   |   9255 |   993 |     89.3% |         1431 |           84.5% | learning             |
| splincode-review                |   1599 |   564 |     64.7% |          962 |           39.8% | dispatch             |
| sprint-retrospective            |   1473 |   423 |     71.3% |          899 |           39.0% | workflow             |
| typescript-engineering-review   |   2136 |   736 |     65.5% |         1100 |           48.5% | types                |

Entry total 34,567 → 9,116 tokens (73.6% reduction). One illustrative route per skill totals 16,403 (52.5% reduction). The route mix weights long skills heavily. Only three of eleven sample routes save at least half individually. Loading all root Markdown now costs 36,515 tokens, up 5.6%. Avoid eager loading.

The examples model new top-level pages only. Previously shared references, prompts, tool output, other skills, optional training, cache and generated tokens are excluded. The official angular-developer entry at `292159b1144a3f7c33f682d5b73e8b6e3ccd97c5` measures 2,698 tokens. Angular-RU feature development measures 3,127 before, 888 now, 1,902 with forms and verification. These are input sizes, not model scores.

## Reproduction

Use Node 24 and dependencies from the Angular benchmark in #28. Run from the repository root. The last argument is optional.

```sh
base=$(mktemp -d)
git archive 4ee76968be8aff6278739e435cc578814d87d2d0 skills | tar -x -C "$base"
node evals/angular/audit.ts "$base/skills" skills /tmp/official.md

# Машиночитаемый отчет для CI и сравнений
node evals/angular/audit.ts "$base/skills" skills /tmp/official.md --json > context-audit.json
```

JSON-отчет содержит inventory каждого entry point, все дополнительные Markdown-страницы,
их размер, явно объявленный route, размер полного route и сумму при eager loading. Для
каждого skill и для totals он также выдает `entryReduction`, `routeReduction`, `eagerTokens`
и `eagerReduction`, рассчитанные из сырых token counts до округления. Скрипт завершается
с ошибкой, если объявленная route-страница отсутствует. Эти числа описывают размер входа
и не являются результатом модели.

## Release criteria

Keep this change in review until #23 has paired native task traces on the same models. Compare median and p95 actual input, all newly loaded pages, activation, hidden tests, review misses, false positives and style violations. Include full-stack and training-heavy paths. Preserve all safety checks. Missing trials cannot establish equivalence.

### Uncached trace audit

When native traces become available, validate them before calculating the
context result:

```bash
python3 -m evals.angular.uncached path/to/traces.json > uncached-report.json
```

The input must contain at least three paired `before`/`after` trials for
each skill and task, a matching prompt hash within that group, the same model revision and tools across groups, and
`cache: "disabled"` on every trace. The report contains observed median and
p95 input tokens and latency per skill plus paired input reduction. It is
measurement evidence only: it does not claim that a skill was natively
activated, that a model improved, or that task quality stayed unchanged.
