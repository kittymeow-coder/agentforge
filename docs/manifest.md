# Manifest v1 reference

The JSON object must include `schema_version: 1` and `project` (a portable
identifier, 1–64 ASCII alphanumeric characters plus ".", "_" or "-" after the
first character). Unknown fields are errors. JSON object keys must be unique.

| Field | Type | Default |
| --- | --- | --- |
| tools | array | [] |
| mcp | array | [] |
| skills | array | [] |

Lists are limited to 256 entries. Commands must be executable names, not shell
strings or paths. `required` defaults to true; missing optional tools produce
warnings. Each command may appear only once.

MCP entries require `path`, `format` (json or toml) and a nonempty list
`servers` of unique portable identifiers. Exactly one server table is
recognized for each file. A required entry must have exactly one of
`command` or `url`. When present, local `args` and `env` have string values.
Unknown fields inside actual client configuration are ignored. Server names
not listed in the manifest are not validated. Remote headers, authentication,
client-specific settings and launch parameters are beyond v1's scope.

Skills require `path` and `name`. The path must end with
`<name>/SKILL.md`. Names are lowercase ASCII letters/numbers with optional
single hyphens between segments, up to 64 characters. Metadata starts and
ends with a line containing exactly three hyphens. Use unique simple
single-line keys and non-empty scalar values. Empty lines and full-line
comments are allowed; nested YAML, folded values, anchors, and complex
quoted escapes are unsupported. Required keys: `name` and `description`.
A non-empty Markdown instruction body follows.

All paths must be relative to the explicit workspace root and use forward
slashes. Absolute paths, parent/dot components, ambiguous Windows paths,
symlinks and reparse points within the workspace are not accepted. Each
input is limited to 1 MiB and must be UTF-8 (BOM accepted). Duplicate
MCP and skill paths are errors.

An editor-oriented structural schema is provided at
`schema/manifest-v1.schema.json`; the CLI is authoritative for additional
cross-field and filesystem checks not expressed in the schema.

## JSON report contract

Report schema version 1 has `mode`, `ok`, `summary` (pass/warning/error
counts), and `checks`. Each check has a stable category `code`, `status`,
`location` (zero-based positional manifest reference), and fixed English
`message`. A schema error prevents deeper checks to avoid interpreting
malformed inputs.
