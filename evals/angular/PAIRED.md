# Paired selection report

Use the same pinned checkout and official skill file for planning and measurement. Follow README.md to install the fixture dependencies and verify the 30 cases. Record the Git revision with the output files.

```sh
python3 -m evals.angular.compare /tmp/official.md --trials 3 >plan.jsonl
# Only with an approved model and budget for 270 inference requests
python3 -m evals.angular.compare /tmp/official.md --trials 3 --provider groq --model MODEL >results.jsonl
python3 -m evals.angular.paired plan.jsonl results.jsonl
```

This CLI grades selection logs only. It does not send data or call models. Keep the plan immutable and separate from the results. Records must match task, trial, arm, entry hash, shared task prompt hash and the full message-list hash (including the system instruction). Older logs without the full message hash cannot establish the same plan; regenerate the plan and results. The report recomputes outcomes from individual observations and ignores the provider run's summary. A missing or blocked measurement suppresses relative scores and exits 2. An invalid answer counts as an unsuccessful attempt. Token totals are null unless coverage is complete. Provider pricing is not inferred.

For each control, wins and losses count paired attempts out of 90. The percentage-point difference averages the three paired differences per task, then averages over all 30 tasks. The percentile interval uses 5,000 seeded bootstrap resamples of whole tasks. It describes task mix sensitivity within this authored suite. Related cases and shared libraries can induce dependence. Do not infer population-wide model rankings, native routing quality or successful edits from selection results.
