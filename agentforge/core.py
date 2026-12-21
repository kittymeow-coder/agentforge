"""Local, read-only validation. Never resolve credentials or execute tools."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json
from pathlib import Path, PureWindowsPath
import re
import shutil
import stat
import tomllib
from typing import Any

MAX_FILE_BYTES = 1024 * 1024
MAX_ENTRIES = 256
IDENT = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}\Z")
SKILL_NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")


class InputError(Exception):
    """An error with a fixed, safe-to-report explanation."""


@dataclass(frozen=True)
class Check:
    location: str
    code: str
    status: str
    message: str


class Report:
    def __init__(self, mode: str):
        self.mode = mode
        self.checks: list[Check] = []

    def add(self, location: str, code: str, status: str, message: str) -> None:
        self.checks.append(Check(location, code, status, message))

    @property
    def exit_code(self) -> int:
        return int(any(c.status == "error" for c in self.checks))

    def as_dict(self) -> dict[str, Any]:
        counts = {s: sum(c.status == s for c in self.checks)
                  for s in ("pass", "warning", "error")}
        return {"schema_version": 1, "mode": self.mode, "ok": not self.exit_code,
                "summary": counts, "checks": [asdict(c) for c in self.checks]}


def _reject_duplicate(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise InputError("JSON contains a duplicate object key.")
        result[key] = value
    return result


def _reject_constant(_value: str) -> Any:
    raise InputError("JSON contains a non-standard numeric constant.")


def read_local(root: Path, relative: Any) -> str:
    """Read a bounded regular file inside root, rejecting absolute paths and links.

    This protects against accidental reads beyond the workspace, not concurrent
    hostile filesystem mutations; run only on workspaces you control.
    """
    if not _valid_path(relative):
        raise InputError("Expected a portable workspace-relative file path.")
    parts = relative.split("/")
    file = root
    try:
        for part in parts:
            file = file / part
            info = file.lstat()
            if (stat.S_ISLNK(info.st_mode)
                    or getattr(info, "st_file_attributes", 0)
                    & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
                raise InputError("Symbolic links and reparse points are not allowed.")
        file.resolve(strict=True).relative_to(root)
        if not stat.S_ISREG(file.stat().st_mode):
            raise InputError("Expected a regular file.")
        with file.open("rb") as handle:
            data = handle.read(MAX_FILE_BYTES + 1)
        if len(data) > MAX_FILE_BYTES:
            raise InputError("File exceeds the 1 MiB input limit.")
        return data.decode("utf-8-sig")
    except InputError:
        raise
    except (OSError, ValueError, RuntimeError):
        raise InputError("File is missing, inaccessible, outside workspace or not valid UTF-8.") from None


def parse_config(raw: str, kind: str) -> dict[str, Any]:
    try:
        if kind == "json":
            value = json.loads(raw, object_pairs_hook=_reject_duplicate,
                               parse_constant=_reject_constant)
        elif kind == "toml":
            value = tomllib.loads(raw)
        else:
            raise InputError("Unsupported configuration format.")
    except (ValueError, RecursionError):
        raise InputError("Configuration cannot be parsed.") from None
    if not isinstance(value, dict):
        raise InputError("Configuration must be an object or TOML table.")
    return value


def _valid_ident(value: Any) -> bool:
    return isinstance(value, str) and bool(IDENT.fullmatch(value))


def _valid_path(value: Any) -> bool:
    if not isinstance(value, str) or not value or PureWindowsPath(value).drive:
        return False
    # Exclude Windows device names, forbidden characters and aliasing via
    # trailing periods/spaces, including when running on POSIX.
    for part in value.split("/"):
        if (not part or part in (".", "..") or part.endswith((".", " "))
                or any(c in '<>:"\\|?*' or ord(c) < 32 for c in part)):
            return False
        device = part.split(".", 1)[0].upper().rstrip(" ")
        if device in {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} or re.fullmatch(
                r"(?:COM|LPT)[0-9¹²³]", device):
            return False
    return True


def validate_manifest(doc: dict[str, Any], report: Report) -> bool:
    start_errors = sum(c.status == "error" for c in report.checks)

    def err(loc: str, message: str) -> None:
        report.add(loc, "manifest.schema", "error", message)

    if set(doc) - {"schema_version", "project", "tools", "mcp", "skills"}:
        err("manifest", "Unexpected top-level field.")
    if type(doc.get("schema_version")) is not int or doc["schema_version"] != 1:
        err("manifest", "schema_version must be integer 1.")
    if not _valid_ident(doc.get("project")):
        err("manifest", "project must be a portable identifier (1–64 characters).")

    for section, required, permitted in [
        ("tools", {"command"}, {"command", "required"}),
        ("mcp", {"path", "format", "servers"}, {"path", "format", "servers"}),
        ("skills", {"path", "name"}, {"path", "name"}),
    ]:
        entries = doc.get(section, [])
        if not isinstance(entries, list) or len(entries) > MAX_ENTRIES:
            err(section, "Expected a list of at most 256 entries.")
            continue
        seen: set[str] = set()
        for i, entry in enumerate(entries):
            loc = f"{section}[{i}]"
            if not isinstance(entry, dict):
                err(loc, "Expected an object.")
                continue
            if required - set(entry) or set(entry) - permitted:
                err(loc, "Entry has missing or unexpected fields.")
                continue
            identifier = entry["command"] if section == "tools" else entry["path"]
            valid = _valid_ident(identifier) if section == "tools" else _valid_path(identifier)
            if not valid:
                err(loc, "Invalid command identifier or workspace-relative path.")
            elif identifier in seen:
                err(loc, "Duplicate entry.")
            else:
                seen.add(identifier)
            if section == "tools" and type(entry.get("required", True)) is not bool:
                err(loc, "required must be a boolean.")
            if section == "mcp":
                if entry["format"] not in ("json", "toml"):
                    err(loc, "format must be json or toml.")
                servers = entry["servers"]
                if (not isinstance(servers, list) or not 1 <= len(servers) <= MAX_ENTRIES
                        or not all(_valid_ident(s) for s in servers)
                        or len(set(servers)) != len(servers)):
                    err(loc, "servers must be a non-empty list of unique identifiers.")
            if section == "skills":
                name = entry["name"]
                if not isinstance(name, str) or len(name) > 64 or not SKILL_NAME.fullmatch(name):
                    err(loc, "name must be a lowercase hyphen-separated skill identifier.")
                if valid and (identifier.split("/")[-1] != "SKILL.md"
                              or len(identifier.split("/")) < 2
                              or identifier.split("/")[-2] != name):
                    err(loc, "Path must end in <skill-name>/SKILL.md.")

    ok = sum(c.status == "error" for c in report.checks) == start_errors
    if ok:
        report.add("manifest", "manifest.schema", "pass", "Manifest schema is valid.")
    return ok


def inspect_tools(entries: list[dict[str, Any]], report: Report) -> None:
    for i, entry in enumerate(entries):
        loc = f"tools[{i}]"
        # Do not execute commands, reveal discovered paths, or inspect their contents.
        try:
            found = bool(shutil.which(entry["command"]))
        except OSError:
            found = False
        if found:
            report.add(loc, "tool.available", "pass", "Executable is discoverable.")
        else:
            status = "error" if entry.get("required", True) else "warning"
            report.add(loc, "tool.missing", status, "Executable not found on PATH.")


def inspect_mcp(root: Path, entries: list[dict[str, Any]], report: Report) -> None:
    for i, entry in enumerate(entries):
        loc = f"mcp[{i}]"
        try:
            doc = parse_config(read_local(root, entry["path"]), entry["format"])
        except InputError as exc:
            report.add(loc, "mcp.read", "error", str(exc))
            continue
        keys = ("mcpServers", "mcp_servers") if entry["format"] == "json" else ("mcp_servers",)
        present = [key for key in keys if key in doc]
        if len(present) != 1 or not isinstance(doc[present[0]], dict):
            report.add(loc, "mcp.table", "error", "Expected exactly one supported MCP server table.")
            continue
        table = doc[present[0]]
        for j, server in enumerate(entry["servers"]):
            slot = f"{loc}.servers[{j}]"
            if server not in table:
                report.add(slot, "mcp.missing", "error", "Required server is not configured.")
                continue
            config = table[server]
            if not isinstance(config, dict):
                report.add(slot, "mcp.shape", "error", "Server configuration must be an object.")
                continue
            has_command, has_url = "command" in config, "url" in config
            if has_command == has_url:
                report.add(slot, "mcp.transport", "error", "Specify exactly one of command or url.")
                continue
            value = config["command"] if has_command else config["url"]
            if not isinstance(value, str) or not value.strip() or "\x00" in value:
                report.add(slot, "mcp.transport", "error", "Transport target must be a non-empty string.")
                continue
            if has_url:
                from urllib.parse import urlsplit
                try:
                    parsed = urlsplit(value)
                    valid_url = (parsed.scheme in {"http", "https"} and bool(parsed.hostname)
                                 and not any(c.isspace() for c in value))
                    _ = parsed.port
                except ValueError:
                    valid_url = False
                if not valid_url:
                    report.add(slot, "mcp.url", "error", "Remote target must be an HTTP(S) URL with a host.")
                    continue
            if has_command and "args" in config and (
                not isinstance(config["args"], list)
                or not all(isinstance(arg, str) and "\x00" not in arg for arg in config["args"])
            ):
                report.add(slot, "mcp.args", "error", "Command arguments must be a list of strings.")
                continue
            if "env" in config and (not isinstance(config["env"], dict)
                    or not all(isinstance(v, str) for v in config["env"].values())):
                report.add(slot, "mcp.env", "error", "Environment mapping must contain string values.")
                continue
            report.add(slot, "mcp.configured", "pass", "Required server has a supported transport shape.")


def inspect_skills(root: Path, entries: list[dict[str, Any]], report: Report) -> None:
    for i, entry in enumerate(entries):
        loc = f"skills[{i}]"
        try:
            content = read_local(root, entry["path"])
            validate_skill(content, entry["name"])
        except InputError as exc:
            report.add(loc, "skill.invalid", "error", str(exc))
        else:
            report.add(loc, "skill.valid", "pass", "Skill has matching metadata and instruction content.")


def validate_skill(content: str, expected_name: str) -> None:
    """Validate the documented simple frontmatter subset, not arbitrary YAML."""
    lines = content.splitlines()
    if not lines or lines[0] != "---":
        raise InputError("Skill must start with a frontmatter delimiter.")
    try:
        end = lines.index("---", 1)
    except ValueError:
        raise InputError("Skill frontmatter is not closed.") from None
    fields: dict[str, str] = {}
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.fullmatch(r"([a-zA-Z][a-zA-Z0-9_-]*):[ \t]*(.*)", line)
        if not match:
            raise InputError("Skill metadata must use simple single-line key/value fields.")
        key, value = match.groups()
        if key in fields:
            raise InputError("Skill metadata contains a duplicate key.")
        value = value.strip()
        if not value or value[0] in "|>!&*[{":
            raise InputError("Skill metadata must use non-empty scalar values.")
        if value[0] in "'\"":
            if len(value) < 2 or value[-1] != value[0]:
                raise InputError("Skill metadata has an unclosed quoted value.")
            value = value[1:-1]
            if "\\" in value or not value.strip():
                raise InputError("Complex or empty quoted metadata is unsupported.")
        elif " #" in value or ": " in value:
            raise InputError("Quote metadata containing inline comment or mapping delimiters.")
        fields[key] = value
    if fields.get("name") != expected_name:
        raise InputError("Skill name does not match the manifest.")
    if not fields.get("description", "").strip():
        raise InputError("Skill description is required.")
    if not any(line.strip() for line in lines[end + 1:]):
        raise InputError("Skill instruction body is empty.")


def run_checks(root: Path, manifest: str, mode: str) -> Report:
    report = Report(mode)
    try:
        root = root.resolve(strict=True)
        if not root.is_dir():
            raise InputError("Workspace root must be a directory.")
        doc = parse_config(read_local(root, manifest), "json")
    except InputError as exc:
        report.add("manifest", "manifest.read", "error", str(exc))
        return report
    except (OSError, ValueError, RuntimeError):
        report.add("manifest", "root.invalid", "error", "Workspace root is inaccessible.")
        return report
    if validate_manifest(doc, report) and mode == "doctor":
        inspect_tools(doc.get("tools", []), report)
        inspect_mcp(root, doc.get("mcp", []), report)
        inspect_skills(root, doc.get("skills", []), report)
    return report
