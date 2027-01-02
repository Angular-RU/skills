# Cross-model learning evidence

This validator is model-free:

    python3 -m unittest discover -s tests -p 'test_angular_learning.py' -v

Each public experiment freezes:

- model and model revision;
- Angular/framework and skill revisions;
- a SHA-256 memory snapshot;
- a paired baseline/candidate run using the same prompts and tools;
- independent human feedback with traceable public evidence;
- tokens and successful fixes for cost per successful fix.

`evals.angular.learning` requires transfer to a different target model. A framework
version change invalidates the memory snapshot and produces `INCOMPLETE`; it is
never silently treated as successful transfer. A blocked or unavailable model is
reported as `BLOCKED` and does not enter a success claim. Human ratings are kept
separate from paired causal outcomes.

This is an evidence contract, not a model run. It does not authorize paid
providers, use credentials, or claim that GLM, Claude, GPT, Gemini, DeepSeek, or
any local model was actually executed. Add only public, reproducible records from
authorized runs.
