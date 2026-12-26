"""Prepare the dedicated ADK pilot environment; no model requests."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import venv

REQUIREMENTS = Path(__file__).with_name("requirements.txt")
VERSION = "2.17.1"
PROBE = (
    "import importlib.metadata as m, sys; "
    "from google.adk import Workflow; from google.adk.runners import InMemoryRunner; "
    "assert sys.version_info[:2] == (3, 12) and sys.prefix != sys.base_prefix; "
    f"assert m.version('google-adk') == '{VERSION}'"
)


def target():
    return Path.home() / ".venvs" / f"agent-workflow-adk-{VERSION}"


def interpreter(root):
    return root / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")


def valid_venv(root):
    return (not root.is_symlink() and not root.parent.is_symlink()
            and (root / "pyvenv.cfg").is_file()
            and interpreter(root).is_file())


def probe(root):
    if not valid_venv(root):
        return False
    result = subprocess.run(
        [str(interpreter(root)), "-I", "-c", PROBE],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        timeout=30, check=False,
    )
    return result.returncode == 0


def setup(root, approved):
    if not approved:
        raise ValueError("setup requires --yes")
    if sys.version_info[:2] != (3, 12):
        raise ValueError("Run setup with Python 3.12")
    if root.is_symlink() or root.parent.is_symlink():
        raise ValueError("Refusing symlinked environment location")
    if REQUIREMENTS.read_text(encoding="utf-8").strip() != f"google-adk=={VERSION}":
        raise ValueError("Unexpected ADK requirement")
    if probe(root):
        return
    marker = root / ".adk-pilot-managed"
    if root.exists():
        if (not valid_venv(root) or not marker.is_file() or marker.is_symlink()
                or marker.read_text(encoding="utf-8").strip() != VERSION):
            raise ValueError("Existing unmanaged environment; not modifying it")
    else:
        root.parent.mkdir(parents=True, exist_ok=True)
        venv.EnvBuilder(with_pip=True).create(root)
        marker.write_text(VERSION + "\n", encoding="utf-8")
    result = subprocess.run(
        [str(interpreter(root)), "-I", "-m", "pip", "install",
         "--disable-pip-version-check", "--no-input", "-r", str(REQUIREMENTS)],
        cwd=root.parent, timeout=600, check=False,
        stdout=sys.stderr,
    )
    if result.returncode or not probe(root):
        raise ValueError("ADK installation or import verification failed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("setup", "status", "doctor"))
    parser.add_argument("--yes", action="store_true", help="approve dependency installation")
    args = parser.parse_args()
    root = target()
    report = {"status": "NOT_READY", "python": str(interpreter(root)),
              "required_version": VERSION, "model_probe": "NOT_RUN"}
    try:
        if args.command == "setup":
            setup(root, args.yes)
        if probe(root):
            report["status"] = "READY"
        else:
            report["reason"] = "Missing or incompatible ADK environment"
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        report["reason"] = str(error) if isinstance(error, ValueError) else type(error).__name__
    print(json.dumps(report))
    return 0 if report["status"] == "READY" else 1


if __name__ == "__main__":
    raise SystemExit(main())
