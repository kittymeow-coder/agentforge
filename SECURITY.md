# Security boundaries

AgentForge is a read-only diagnostic utility for workspaces you control.
It opens only the manifest and referenced files within the chosen root, with
portable-path checks and bounded reads. It does not start executables, import
skill scripts, connect to URLs, install packages, or expand secrets. Executable
discovery uses Python's platform-specific lookup rules without executing
the discovered file.

Reports contain fixed diagnostic strings and entry positions instead of raw
configuration contents. This reduces accidental disclosure, but does not
make AgentForge a secret scanner or guarantee anonymity: positional results
can still expose information about workspace structure.

The path checks reject symlinks and filesystem reparse points within the
workspace. As a local preflight utility, it is not a hardened sandbox against
a concurrent attacker who can mutate files between validation and opening.
Hard links and hostile filesystem behavior are not isolated. Only check
trusted workspaces. A chosen workspace root is resolved before inspection.

Report suspected vulnerabilities privately to the repository owner if a
private channel is available; otherwise request a private reporting route
without posting exploit details or credentials publicly.
