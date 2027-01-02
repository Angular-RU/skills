# Angular IDE toolchain evidence

This contract validates a sanitized trace exported by a real IDE integration. It does not start an IDE, call a model, or turn a fixture into IDE evidence.

The trace must prove that the client used a public Angular project in read-only mode, did not use network access, and recorded the compiler/Nx/Taiga checks. Run the validator from a trusted checkout:

```sh
python3 -m evals.angular.ide_trace trace.json
```

A missing IDE session must be reported with `status: "BLOCKED"` and an explicit fallback such as `compiler-only` or `nx-only`. It must never be reported as a successful IDE run.
