# Local CPU benchmark

GitHub retired [GitHub Models](https://docs.github.com/en/github-models) on July 30, 2026. This workflow runs [Qwen2.5-Coder 1.5B Instruct](https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct/tree/2e1fd397ee46e1388853d2af2c993145b0f1098a) locally on a standard public Linux runner. It uses safetensors and a fixed model revision. No inference credentials, external inference calls or provider fallback. It downloads public packages and model weights. Runner and storage usage still follow GitHub's plan limits.

The smoke test runs weekly on Monday at 05:17 UTC after merge, on manual dispatch and on changes to the smoke workflow or runner in same-repository PRs. Results in smoke.json include the commit, model, choice scores, timing, tokens and a separate repair trace. Test failures by the model are data. Failure to execute the comparison is an infrastructure failure. The job does not certify a quality threshold.

Use the workflow setup and run python -m evals.angular.local_model /tmp/official.md --task search-race for one task. The selection comparison uses three fresh prompts and a fixed choice permutation. The generated repair uses Angular-RU only, with at most two attempts and a fresh sandbox per attempt. This single example cannot rank skills or models. Keep reports free of source, model answers and credentials.

For unary RxJS projection calls the first edit can replace a single imported operator. The model receives the task, original call and available RxJS imports. It does not receive the three choices, answer key or tests. The adapter preserves the original signature and records the edit type. If verification fails, one complete expression retry is allowed. Other tasks use full expressions from the start.
