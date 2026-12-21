from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from agentforge.core import MAX_FILE_BYTES, run_checks


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.doc = {"schema_version": 1, "project": "test-project"}

    def write(self, path, content):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding="utf-8")

    def run_report(self, mode="doctor"):
        self.write("agentforge.json", json.dumps(self.doc))
        return run_checks(self.root, "agentforge.json", mode)

    def mcp(self, config, kind="json", servers=None):
        filename = "config." + kind
        self.doc["mcp"] = [{"path": filename, "format": kind,
                            "servers": ["example"] if servers is None else servers}]
        self.write(filename, json.dumps(config) if isinstance(config, dict) else config)
        return self.run_report()

    def skill(self, content, name="test-skill"):
        filename = "skills/test-skill/SKILL.md"
        self.doc["skills"] = [{"path": filename, "name": name}]
        self.write(filename, content)
        return self.run_report()

    def assert_error(self, report, code):
        self.assertEqual(report.exit_code, 1)
        self.assertTrue(any(c.code == code and c.status == "error" for c in report.checks), report.as_dict())

    def test_minimal_valid_manifest(self):
        self.assertEqual(self.run_report().exit_code, 0)

    def test_manifest_invalid_version(self):
        self.doc["schema_version"] = True
        self.assert_error(self.run_report(), "manifest.schema")

    def test_unknown_manifest_field(self):
        self.doc["unexpected"] = "secret-value"
        report = self.run_report()
        self.assert_error(report, "manifest.schema")
        self.assertNotIn("secret-value", json.dumps(report.as_dict()))

    def test_duplicate_json_keys(self):
        self.write("agentforge.json", '{"project":"a","project":"b","schema_version":1}')
        self.assert_error(run_checks(self.root, "agentforge.json", "validate"), "manifest.read")

    def test_nonstandard_json(self):
        self.write("agentforge.json", '{"schema_version":NaN}')
        self.assert_error(run_checks(self.root, "agentforge.json", "validate"), "manifest.read")

    def test_invalid_entry_types(self):
        for value in [None, True, {}, [None], ["git"], [{"command": []}]]:
            with self.subTest(value=value):
                self.doc["tools"] = value
                self.assert_error(self.run_report(), "manifest.schema")

    def test_duplicate_tools(self):
        self.doc["tools"] = [{"command": "git"}, {"command": "git"}]
        self.assert_error(self.run_report(), "manifest.schema")

    def test_tool_availability(self):
        self.doc["tools"] = [{"command": "git"}]
        with patch("agentforge.core.shutil.which", return_value="/secret/tool/path") as which:
            report = self.run_report()
            self.assertEqual(report.exit_code, 0)
            which.assert_called_once_with("git")
        self.assertNotIn("/secret/tool/path", json.dumps(report.as_dict()))

    def test_optional_tool_missing(self):
        self.doc["tools"] = [{"command": "missing", "required": False}]
        with patch("agentforge.core.shutil.which", return_value=None):
            report = self.run_report()
        self.assertEqual(report.exit_code, 0)
        self.assertEqual(report.as_dict()["summary"]["warning"], 1)

    def test_required_tool_missing(self):
        self.doc["tools"] = [{"command": "missing"}]
        with patch("agentforge.core.shutil.which", return_value=None):
            self.assert_error(self.run_report(), "tool.missing")

    def test_validate_has_no_tool_checks(self):
        self.doc["tools"] = [{"command": "missing"}]
        with patch("agentforge.core.shutil.which", side_effect=AssertionError("must not be called")):
            self.assertEqual(self.run_report("validate").exit_code, 0)

    def test_path_traversal(self):
        for path in ["../config.json", "/tmp/config.json", "C:/config.json", "a\\b", "a/../b",
                     "C:config.json", "a//b", "a/./b", "a\x00b"]:
            with self.subTest(path=path):
                self.doc["mcp"] = [{"path": path, "format": "json", "servers": ["example"]}]
                self.assert_error(self.run_report(), "manifest.schema")

    def test_absolute_manifest_path(self):
        self.assert_error(run_checks(self.root, str(self.root / "secret.json"), "validate"), "manifest.read")

    def test_symbolic_link_blocked(self):
        self.write("actual.json", json.dumps(self.doc))
        try:
            (self.root / "agentforge.json").symlink_to(self.root / "actual.json")
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks not available in this environment")
        self.assert_error(run_checks(self.root, "agentforge.json", "validate"), "manifest.read")

    def test_symlink_parent_blocked(self):
        (self.root / "actual").mkdir()
        self.write("actual/manifest.json", json.dumps(self.doc))
        try:
            (self.root / "linked").symlink_to(self.root / "actual", target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Symlinks not available in this environment")
        self.assert_error(run_checks(self.root, "linked/manifest.json", "validate"), "manifest.read")

    def test_size_limit(self):
        (self.root / "agentforge.json").write_bytes(b" " * (MAX_FILE_BYTES + 1))
        self.assert_error(run_checks(self.root, "agentforge.json", "validate"), "manifest.read")

    def test_non_utf8(self):
        (self.root / "agentforge.json").write_bytes(b"\xff\xfe")
        self.assert_error(run_checks(self.root, "agentforge.json", "validate"), "manifest.read")

    def test_regular_file_required(self):
        (self.root / "agentforge.json").mkdir()
        self.assert_error(run_checks(self.root, "agentforge.json", "validate"), "manifest.read")

    def test_missing_manifest(self):
        self.assert_error(run_checks(self.root, "missing.json", "validate"), "manifest.read")

    def test_valid_json_mcp(self):
        self.assertEqual(self.mcp({"mcpServers": {"example": {"command": "imaginary", "args": ["-m", "test"]}}}).exit_code, 0)

    def test_valid_toml_mcp(self):
        self.assertEqual(self.mcp('[mcp_servers.example]\nurl = "https://example.invalid/mcp"', "toml").exit_code, 0)

    def test_mcp_missing_server(self):
        self.assert_error(self.mcp({"mcpServers": {}}), "mcp.missing")

    def test_mcp_bad_server_shape(self):
        self.assert_error(self.mcp({"mcpServers": {"example": None}}), "mcp.shape")

    def test_ambiguous_mcp_tables(self):
        self.assert_error(self.mcp({"mcp_servers": {}, "mcpServers": {}}), "mcp.table")

    def test_mcp_transport_exclusive(self):
        self.assert_error(self.mcp({"mcpServers": {"example": {"command": "x", "url": "https://example.invalid"}}}), "mcp.transport")

    def test_mcp_invalid_remote_url(self):
        for value in ["file:///etc/passwd", "https:///mcp", "https://host:abc/mcp", "https://a b", "http://["]:
            with self.subTest(value=value):
                self.assert_error(self.mcp({"mcpServers": {"example": {"url": value}}}), "mcp.url")

    def test_mcp_invalid_args(self):
        self.assert_error(self.mcp({"mcpServers": {"example": {"command": "x", "args": [3]}}}), "mcp.args")

    def test_mcp_invalid_env(self):
        self.assert_error(self.mcp({"mcpServers": {"example": {"command": "x", "env": {"KEY": 3}}}}), "mcp.env")

    def test_mcp_secrets_not_in_report(self):
        secret = "private-credential-example"
        report = self.mcp({"mcpServers": {"example": {"command": "x",
            "args": [secret], "env": {"TOKEN": secret}}}})
        self.assertEqual(report.exit_code, 0)
        self.assertNotIn(secret, json.dumps(report.as_dict()))
        report = self.mcp('{"token":"' + secret + '", invalid}')
        self.assert_error(report, "mcp.read")
        self.assertNotIn(secret, json.dumps(report.as_dict()))

    def test_mcp_does_not_execute_server(self):
        with patch("subprocess.Popen", side_effect=AssertionError("execution forbidden")):
            report = self.mcp({"mcpServers": {"example": {"command": "never-run-me"}}})
        self.assertEqual(report.exit_code, 0)

    def test_invalid_toml_sanitized(self):
        report = self.mcp('[mcp_servers.example]\nurl = "secret-token', "toml")
        self.assert_error(report, "mcp.read")
        self.assertNotIn("secret-token", json.dumps(report.as_dict()))

    def test_valid_skill(self):
        report = self.skill("---\nname: test-skill\ndescription: 'A simple skill'\n---\n# Instructions\n")
        self.assertEqual(report.exit_code, 0)

    def test_missing_skill_description(self):
        self.assert_error(self.skill("---\nname: test-skill\n---\nBody"), "skill.invalid")

    def test_skill_name_mismatch(self):
        self.assert_error(self.skill("---\nname: other\ndescription: test\n---\nBody"), "skill.invalid")

    def test_skill_empty_body(self):
        self.assert_error(self.skill("---\nname: test-skill\ndescription: test\n---\n"), "skill.invalid")

    def test_skill_duplicate_fields(self):
        self.assert_error(self.skill("---\nname: test-skill\nname: test-skill\ndescription: test\n---\nBody"), "skill.invalid")

    def test_skill_unsupported_multiline_yaml(self):
        self.assert_error(self.skill("---\nname: test-skill\ndescription: >\n  a test\n---\nBody"), "skill.invalid")

    def test_skill_unclosed_frontmatter(self):
        self.assert_error(self.skill("---\nname: test-skill\ndescription: test\nBody"), "skill.invalid")

    def test_invalid_skill_path(self):
        self.assert_error(self.skill("---\nname: another\ndescription: test\n---\nBody", name="another"), "manifest.schema")

    def test_reports_do_not_mutate_workspace(self):
        self.write("agentforge.json", json.dumps(self.doc))
        before = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        run_checks(self.root, "agentforge.json", "doctor")
        after = {p.relative_to(self.root): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        self.assertEqual(before, after)


class CLITests(unittest.TestCase):
    def test_example_doctor_json(self):
        root = Path(__file__).resolve().parents[1]
        result = subprocess.run([sys.executable, "-m", "agentforge", "doctor", "--root",
                                 "examples", "--json"], cwd=root, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertTrue(json.loads(result.stdout)["ok"])

    def test_error_exit_status(self):
        result = subprocess.run([sys.executable, "-m", "agentforge", "validate",
                                 "--manifest", "no-such-manifest.json", "--json"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertFalse(json.loads(result.stdout)["ok"])

    def test_version(self):
        result = subprocess.run([sys.executable, "-m", "agentforge", "--version"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), "agentforge 0.1.1")


if __name__ == "__main__":
    unittest.main()
