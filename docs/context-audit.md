### Uncached trace audit

When native traces become available, validate them before calculating the
context result:

```bash
python3 -m evals.angular.uncached path/to/traces.json > uncached-report.json
```

The input must contain at least three paired `before`/`after` trials for
each task, the same model revision, prompt hash and tools, and
`cache: "disabled"` on every trace. The report contains observed median and
p95
input tokens and latency per skill plus paired input reduction. It is
measurement evidence only: it does not claim that a skill was natively
activated, that a model improved, or that task quality stayed unchanged.
