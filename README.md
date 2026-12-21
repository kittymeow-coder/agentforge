<a href="https://github.com/kittymeow-coder/agentforge/actions/workflows/ci.yml"><img alt="CI status" src="https://github.com/kittymeow-coder/agentforge/actions/workflows/ci.yml/badge.svg"></a>

<p align="center"><img src="assets/banner.svg" alt="AgentForge — Build. Validate. Reproduce." width="100%"></p>

<p align="center">
  <img alt="Version 0.1.1" src="https://img.shields.io/badge/version-0.1.1-8b5cf6">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-3776AB">
  <img alt="MIT license" src="https://img.shields.io/badge/license-MIT-22c55e">
  <img alt="Alpha" src="https://img.shields.io/badge/status-alpha-amber">
</p>

# AgentForge

[Quick start](#quick-start) · [Commands](#commands) · [Architecture](#architecture) · [Roadmap](#roadmap) · [Contribute](CONTRIBUTING.md)

**A read-only readiness checker for portable AI-agent workspaces.**

When an AI workflow moves to another computer or collaborator, it can fail
because a tool is missing, an MCP server is not configured, or a skill file
does not have the expected metadata. AgentForge records those requirements in
one small manifest and checks them before work starts.

AgentForge v0.1.1 is an early, local-first CLI. It is not an MCP host, agent
runtime, configuration installer, or secret manager.

## Quick start

Requirements: Python 3.11 or newer; Git for the included example only.
There are no third-party runtime dependencies and no API keys are required.

From the extracted repository directory:

```powershell
python -m agentforge --version
python -m agentforge validate --root examples
python -m agentforge doctor --root examples
python -m unittest discover -s tests -v
```

On Windows, if `python` is not available but the Python launcher is installed,
use `py -3` instead. On macOS or Linux, use `python3` if needed.

The bundled example checks for Git, optionally Node.js, a JSON MCP entry, a TOML
MCP entry and a skill. Its MCP entries are placeholders, not running services.

Expected output when all example checks pass:

```text
[PASS] manifest: Manifest schema is valid.
[PASS] tools[0]: Executable is discoverable.
[PASS] tools[1]: Executable is discoverable.
[PASS] mcp[0].servers[0]: Required server has a supported transport shape.
[PASS] mcp[1].servers[0]: Required server has a supported transport shape.
[PASS] skills[0]: Skill has matching metadata and instruction content.
Result: 6 passed, 0 warning(s), 0 error(s).
```

## Your own workflow

Create an `agentforge.json` file in your workspace:

```json
{
  "schema_version": 1,
  "project": "story-production",
  "tools": [{"command": "git"}, {"command": "node", "required": false}],
  "mcp": [
    {"path": "configs/client.toml", "format": "toml", "servers": ["studio"]}
  ],
  "skills": [
    {"path": "skills/storyboard/SKILL.md", "name": "storyboard"}
  ]
}
```

The paths in this example are illustrative; create the referenced files
or change the manifest to point to existing, workspace-local files. Never
commit real API tokens. See [manifest reference](docs/manifest.md) and
[security boundaries](SECURITY.md).

```powershell
python -m agentforge doctor --root path/to/workspace --json
```

## Commands

| Command | Purpose |
| --- | --- |
| `validate` | Validate the manifest schema without inspecting listed files or tools. |
| `doctor` | Validate the manifest, discover executables, inspect MCP transport declarations and skill metadata. |
| `--json` | Return a versioned report for CI or other tools. |
| `--root DIR` | Select the workspace; defaults to current directory. |
| `--manifest FILE` | Select a manifest relative to that workspace; defaults to `agentforge.json`. |

Exit codes: 0 = no errors (warnings allowed); 1 = one or more failed checks;
2 = invalid CLI arguments. Reports identify entries by list position rather
than printing raw paths, commands, URLs, secret values or parser error snippets.

## What it checks

- Manifest structure, supported versions, duplicate entries and portable paths.
- Required and optional executable names.
- JSON `mcpServers` / `mcp_servers` and TOML `mcp_servers` tables.
- Required server names and basic command or HTTP(S) URL shapes.
- Named `SKILL.md` files with simple frontmatter and non-empty instructions.

Checks are static: they do **not** establish server connectivity, install tools,
validate credentials, verify command versions, or guarantee skill behavior.
The skill metadata parser supports a deliberately limited subset, not all YAML.

## Architecture

```mermaid
flowchart LR
    A[Workspace manifest] --> B[Schema validation]
    B --> C[Tool discovery]
    B --> D[MCP declaration checks]
    B --> E[Skill metadata checks]
    C --> F[Sanitized report]
    D --> F
    E --> F
    F --> G[Terminal or JSON]
```

The CLI never starts MCP servers or runs skill instructions. See the [design notes](docs/design.md) for the implementation boundaries.

## Development

No installation is required when working from the repository root. An optional
local package install using `python -m pip install .` requires setuptools in the
build environment. The distribution name is provisional; no package has been
published to PyPI.

The included CI workflow is designed to run unit tests on Windows and Linux
with Python 3.11–3.13. See [CONTRIBUTING.md](CONTRIBUTING.md),
[design notes](docs/design.md), and [CHANGELOG.md](CHANGELOG.md).

## Roadmap

- Better diagnostics for real-world, nested skill YAML and more MCP client formats.
- Explicit version constraints and tool fingerprints.
- Safe, opt-in reproducibility reports and manifest comparison.
- User feedback from actual workflows before adding orchestration features.

## License

MIT — see [LICENSE](LICENSE).
