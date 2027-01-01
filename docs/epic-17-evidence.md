# Epic #17 evidence

The acceptance suite now contains a real CLI-level paired run in
`tests/test_epic17_measured_cli.py`.

The test:

1. runs `memory.py recall` in a fresh checkout with memory disabled;
2. enables memory, adds one confirmed public fixture rule, and runs the same
   recall command again;
3. derives the Boolean A/B vector from those two CLI outputs;
4. stores the pair as `kind=measured`;
5. generates the weekly report and verifies the measured bucket.

This is an integration result for the review-memory CLI. It is not a model
score, does not call a provider, and must not be used as evidence of model
accuracy or skill lift.

Reproduce with:

```sh
python3 -m unittest tests.test_epic17_measured_cli -v
```

The existing acceptance tests separately cover:

- UTC half-open weekly windows;
- a new database and a legacy database without the `source` column;
- explicit token-budget overrides;
- replay idempotency and conflicting replay rejection;
- separation of synthetic and measured pairs.
