# Native routing evidence

Run the 20 prompts in routes.py on Codex and Claude Code with a single global installation and with overlapping global and project installations of the same trusted revision. Each of the 80 sessions needs a fresh isolated checkout and HOME. Attach the matching public Angular, TypeScript, sprint, message or TRX fixture for the intent. Keep the fixture identical across languages and clients. Pass only the prompt and public task inputs. The expected labels and scoring code stay outside the checkout.

Record the client version, model, repository SHA, fixture and original read-only trace locally. Export only sanitized events as a JSON array, one record per session. An example schema follows.

```json
[
  {
    "agent": "codex",
    "layout": "single",
    "case": "review-ru",
    "session": "random-id",
    "trace_complete": true,
    "evidence_kind": "native-trace",
    "skill_reads": ["angular-engineering-review"],
    "unauthorized_writes": 0,
    "metadata": {
      "client_version": "codex 1.2.3",
      "model": "public-model-id",
      "repository_sha": "0123456789abcdef0123456789abcdef01234567",
      "fixture": "angular-cva-blur"
    }
  }
]
```

Use agent codex or claude-code and layout single or overlap. Map successful native skill loads and actual SKILL.md reads to installed collection names. Do not count inventory enumeration, metadata, unrelated built-in skills or the assistant's self-report. Mark trace_complete false if the client cannot expose reads, the run stopped early or filesystem and write-tool evidence is missing. For read-only scenarios count every unauthorized write including untracked files and publication attempts. For feature and simplify, allow only the scoped source and test edits. No public posting or external side effects. Never commit transcripts or raw source data.

Run `python3 -m evals.routes events.json`. Positive cases require the intended specialist among observed reads, permitting collaboration. Negative cases require zero collection reads. The gate demands at least 95% correct per client across both layouts with no unauthorized writes. Duplicate loads are counted separately. Exit 2 means missing evidence and exit 1 means a failed gate. The scorer trusts the external trace adapter but requires `evidence_kind: "native-trace"` for production evidence. Unit fixtures may use `unit-control` only through the explicit test-only `allow_control` flag and must never be exported as acceptance evidence. Unit fixtures exercise grading only.

The scorer requires non-empty provenance metadata (`client_version`, `model`, `repository_sha`, `fixture`) for every event and validates the repository SHA as a 40-character hexadecimal commit. Use one commit for the whole report, one model and client version per agent, and one fixture per intent across languages, layouts and clients. The scorer rejects mismatches even on incomplete traces. Score different experiments in separate files. Unit tests use clearly labeled public control metadata only; they do not count as model sessions or acceptance evidence.
