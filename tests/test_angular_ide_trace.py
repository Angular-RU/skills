import unittest

from evals.angular.ide_trace import verify


def valid_trace():
    return {
        "status": "PASS",
        "ide_started": True,
        "client": "JetBrains",
        "client_version": "2026.3.1",
        "angular_version": "22.2.6",
        "project": "fixture-app",
        "network": False,
        "write_access": False,
        "checks": ["template", "nx", "taiga-import"],
        "diagnostics": [
            {"file": "src/app.ts", "level": "error", "code": "TS2322"}
        ],
    }


class AngularIdeTraceTest(unittest.TestCase):
    def test_accepts_sanitized_read_only_trace(self):
        report = verify(valid_trace())
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["client"], "jetbrains")
        self.assertEqual(report["diagnostics"], 1)

    def test_rejects_network_or_write_access(self):
        for field in ("network", "write_access"):
            trace = valid_trace()
            trace[field] = True
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "offline and read-only"):
                verify(trace)

    def test_rejects_pass_without_ide_session(self):
        trace = valid_trace()
        trace["ide_started"] = False
        with self.assertRaisesRegex(ValueError, "IDE session"):
            verify(trace)

    def test_accepts_explicit_unavailable_fallback(self):
        report = verify({
            "status": "BLOCKED",
            "ide_started": False,
            "fallback": "compiler-only",
        })
        self.assertEqual(report, {"status": "BLOCKED", "fallback": "compiler-only"})

    def test_rejects_unsafe_project_path(self):
        trace = valid_trace()
        trace["project"] = "../private-project"
        with self.assertRaisesRegex(ValueError, "safe relative path"):
            verify(trace)


if __name__ == "__main__":
    unittest.main()
