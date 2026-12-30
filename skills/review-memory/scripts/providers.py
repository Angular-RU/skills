"""Non-interactive Claude Code compatible backends. No shell or provider fallback."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


class ClaudeCode:
    def __init__(self, provider, model, executable=None):
        if provider not in ("claude", "custom") or not re.fullmatch(
                r"[a-zA-Z0-9][a-zA-Z0-9._:/-]{0,120}(?:\[1m\])?", model):
            raise ValueError("Invalid Claude Code provider or model")
        self.provider, self.model = provider, model
        self.calls = 0
        self.executable = executable

    def __call__(self, job, payload):
        if self.calls >= 48:
            raise ValueError("Request budget exhausted")
        self.last_usage = None
        self.calls += 1
        executable = self.executable
        if executable is None:
            executable = (os.environ.get("REVIEW_MODEL_CLI") if self.provider == "custom"
                          else shutil.which("claude"))
        if not executable or not Path(executable).is_absolute():
            raise ValueError("Configure a trusted absolute CLI path")
        command = [executable, "-p", "--model", self.model, "--output-format", "json",
                   "--no-session-persistence", "--tools", "", "--strict-mcp-config",
                   "--mcp-config", '{"mcpServers":{}}', "--disallowedTools", "mcp__*",
                   "--disable-slash-commands", "--max-turns", "1",
                   "--system-prompt", job + " Output only valid JSON, no markdown."]
        allowed = {"HOME", "USERPROFILE", "PATH", "LANG", "LC_ALL", "SYSTEMROOT",
                   "ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                   "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CONFIG_DIR", "SSL_CERT_FILE",
                   "NODE_EXTRA_CA_CERTS"}
        env = {k: v for k, v in os.environ.items() if k in allowed}
        env["CLAUDE_CODE_SKIP_PROMPT_HISTORY"] = "1"
        with tempfile.TemporaryDirectory(prefix="review-model-") as cwd:
            result = subprocess.run(command, cwd=cwd, env=env, input=json.dumps(payload),
                                    text=True, encoding="utf-8", stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, timeout=120, check=False)
        if result.returncode:
            raise ValueError("Claude Code invocation failed")
        envelope = json.loads(result.stdout)
        if (not isinstance(envelope, dict) or envelope.get("is_error") is not False
                or envelope.get("subtype") != "success"):
            raise ValueError("Unsuccessful Claude Code result")
        self.last_usage = envelope.get("usage")
        answer = json.loads(envelope["result"])
        if not isinstance(answer, dict):
            raise ValueError("Invalid model response")
        return answer
