# Security Policy

## Supported Versions

Only the latest minor release of Leanroot receives security fixes.

| Version | Supported |
|---|---|
| 0.1.x | Yes |

## Scope

Leanroot reads local coding-agent session transcripts to compute aggregate counts and optionally rewrites browser tool inputs in `PreToolUse` hooks (`cap-screenshot.py`, `cap-read-page.py`). Nothing leaves the local machine.

Security issues we take seriously include:
- HTML injection / XSS in `--html` generated reports from untrusted URLs or tool names recorded in transcripts
- Accidental leakage of prompt text, tokens, or secrets into `--save` JSON snapshots
- Unsafe argument mutation or command execution issues in `PreToolUse` hooks

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Report privately through GitHub Security Advisories:
1. Visit [https://github.com/al-kilic/leanroot/security/advisories/new](https://github.com/al-kilic/leanroot/security/advisories/new).
2. Include your Python version, OS, harness, and minimal reproduction steps.

You can expect an initial response within 72 hours.
