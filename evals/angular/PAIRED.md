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

## Five explicit contexts

Use a clean checkout at the exact trigger SHA and the CPU dependencies in angular-local.yml. Record the checkout SHA with both files. The workflow must not silently use an older benchmark commit. The two additional arms load the Superpowers systematic debugging entry and the local entry with fixed public review notes. The notes are authored controls. No user database, online learning or native discovery is involved. The five-arm protocol requires 450 fresh selection calls. Do not combine it with historical three-arm reports. Before interpreting a report, verify that `revision.txt` equals the intended trigger SHA and that the official and Superpowers files still match the pinned digests enforced by `evals.angular.compare`.

```sh
git rev-parse HEAD
curl -fsSL https://raw.githubusercontent.com/obra/superpowers/522986dabe61efd8bee711a6ffe30df679cf6195/skills/systematic-debugging/SKILL.md -o debugging.md
python3 -m evals.angular.compare /tmp/official.md --superpowers debugging.md --trials 3 > five-plan.jsonl
python3 -m evals.angular.compare /tmp/official.md --superpowers debugging.md --trials 3 --cpu > five-results.jsonl
python3 -m evals.angular.paired five-plan.jsonl five-results.jsonl --extended
```


### Verifying the five-context report

Before interpreting an extended CPU report, run the provenance gate from the exact workflow trigger checkout:

\`\`\`sh
python3 -m evals.angular.extended_verify \\
  five-plan.jsonl five-results.jsonl \\
  --revision-file revision.txt \\
  --expected-sha "$(git rev-parse HEAD)" \\
  --official /tmp/official.md \\
  --superpowers debugging.md
\`\`\`

The gate checks the intended trigger SHA, the pinned official and Superpowers digests, all five arms, and exactly 450 completed observations with no blocked calls. It is model-free and fail-closed; control fixtures and incomplete logs cannot produce a ranked report.
