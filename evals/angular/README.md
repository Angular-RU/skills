# Angular repair benchmark

30 authored reproductions on Angular 22.0.0 and RxJS 7.8.2. Ten forms, five signals, three DI, two HTTP and ten stream contracts. No upstream incidents or private code. For each contract the original and a plausible wrong change must fail, and a reference change must pass. A thrown exception fails verification. The model selects one of three implementations. Only trusted fixture code runs. This measures recognition of a repair, not autonomous editing, native skill activation, template compilation or full application success.

From the repository root with Node 24.24 and Python 3.12:

```sh
(cd evals/angular && npm ci --ignore-scripts && npm test)
python3 -m unittest discover -s tests -p test_angular_compare.py
curl -fsSL https://raw.githubusercontent.com/angular/skills/292159b1144a3f7c33f682d5b73e8b6e3ccd97c5/angular-developer/SKILL.md -o /tmp/official.md
python3 -m evals.angular.compare /tmp/official.md --trials 3 > plan.jsonl
```

The runner verifies the official file digest. Record the local commit as well. Each task and trial has the same choice order across three fresh calls. Baseline has no skill. The other arms explicitly include just the official angular-developer or local angular-feature-development entry. Only the task contract and three shuffled, unlabeled candidates are sent; the original is not identified separately. Duplicate or incomplete candidate sets fail before model calls. No references, history, tests, expected outputs or answer index are sent. Each arm uses the same provider and model. Planning makes no model requests.

For an authorized public-data run with GROQ_API_KEY, append `--provider groq --model MODEL` before redirection. Gemini uses GEMINI_API_KEY and `--provider gemini --model MODEL`. Start with `--case search-race` and one trial (3 requests). Three full trials cost 270 requests. Never include private checkout data or expose credentials to PR jobs. Invalid responses count as failures. Blocked calls stop the comparison. Compare per-task results across arms, keeping repeats grouped by task. A uniform random choice among the three unlabeled options succeeds with probability 1/3. The summary counts are descriptive only.
