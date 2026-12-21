# Design and release scope

AgentForge is organized around a workspace manifest rather than a particular
agent runtime. The manifest defines expected dependencies; the doctor compares
that declaration with a local workspace and returns a structured report.

The core is separated from the terminal frontend so future tools can reuse the
same diagnostics. Python 3.11+ provides a standard-library TOML reader, JSON,
filesystem operations, and unit testing. The runtime does not import MCP
SDKs or rely on external packages.

The initial feature selection was informed by public projects in several
adjacent areas: MCP managers, skill registries, agent memory and creative
production tools. This implementation is original and contains no imported
third-party repository source, assets, prompts or private workflow data.

## Non-goals for v0.1

- Automatically downloading or starting MCP servers.
- Acting on remote GitHub repositories or storing credentials.
- Synchronizing personal client configuration or agent memory.
- Generating Roblox games, graphics or video; the illustrative storyboard skill
  is simply an example of declaring a workflow dependency.

## Verification

The release includes automated unit tests and a sample workspace.
A sample configuration passing static checks is not evidence of working
live MCP services. The local release was exercised with Python 3.12 on Linux;
Windows and other versions are targeted by the supplied CI matrix, not
claimed as already verified.
