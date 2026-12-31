# [Angular benchmark](https://angular-ru.github.io/skills/)

Rank by passing isolated repairs, then total repair tokens including retries. Only the Angular-RU arm generates edits. Choice accuracy is a separate paired experiment with three prompt variants per task. The bootstrap resamples tasks. One model cannot establish a cross-model ranking.

## Update a snapshot

Check out the measured commit. Download the angular-full artifact from its successful Angular full benchmark run. Verify the run head matches the report commit and use the pinned official skill from that workflow.

```sh
npm ci --prefix evals/angular --ignore-scripts
python -m dashboard.prepare benchmark.json official.md "$RUN_ID" > /tmp/model.json
```

Use the dashboard scripts from main if the measured commit predates them. Replace the corresponding entry in dashboard/results.json with the projected record. Keep only comparable runs with the same suite, prompts and limits. Submit through a PR. Never copy raw artifacts to public.

```sh
python -m unittest discover -s tests -p test_dashboard_public.py
sh dashboard/build.sh
python -m http.server --directory public
```

Pages deploys reviewed snapshots on main. PRs build without deployment permissions.
