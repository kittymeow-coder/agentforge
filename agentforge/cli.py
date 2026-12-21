"""Command-line interface."""
import argparse
import json
from pathlib import Path

from . import __version__
from .core import run_checks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="agentforge",
        description="Validate portable agent workspace manifests and diagnose local readiness."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("command", choices=["validate", "doctor"],
                        help="validate manifest structure, or also inspect local dependencies")
    parser.add_argument("--root", default=".", type=Path, help="workspace directory (default: current directory)")
    parser.add_argument("--manifest", default="agentforge.json", help="path relative to workspace root")
    parser.add_argument("--json", action="store_true", help="emit a machine-readable report")
    args = parser.parse_args(argv)
    report = run_checks(args.root, args.manifest, args.command)
    result = report.as_dict()
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        for check in report.checks:
            print(f"[{check.status.upper()}] {check.location}: {check.message}")
        summary = result["summary"]
        print(f"Result: {summary['pass']} passed, {summary['warning']} warning(s), "
              f"{summary['error']} error(s).")
    return report.exit_code
