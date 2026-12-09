# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0] - 2026-12-09

### Added
- `skills/leanroot/SKILL.md`: 7-step token, latency, and context hygiene workflow covering local measurement, browser/screenshot discipline, MCP pruning, skill bundling/routing, prompt-cache preservation, subagent/second-vendor delegation, and before/after verification.
- `skills/leanroot/scripts/usage_report.py`: zero-dependency Python 3.9+ local transcript analyzer supporting Claude Code, Google Antigravity, Gemini CLI, and OpenAI Codex CLI logs.
  - Reports prompt-cache hit rate, MCP calls per server, idle and failing (`✘`) MCP servers via `claude mcp list`, browser actions with screenshot counts and inline text KB, top visited domains (`--redact-domains` for sharing), skills used vs unused always-on skills on disk, and top 3 ranked cleanup actions.
  - Supports `--json`, `--save <snapshot.json>`, `--diff <before.json>`, and single-file dark/light visual HTML dashboards (`--html <report.html>`).
- `skills/leanroot/hooks/cap-screenshot.py`: `PreToolUse` guardrail capping Claude in Chrome screenshots at scale `0.5` (`LEANROOT_MAX_SCALE`) across single `computer` calls and `browser_batch` while leaving `zoom` untouched.
- `skills/leanroot/hooks/cap-read-page.py`: optional `PreToolUse` guardrail capping uncapped full-page `read_page` accessibility trees at depth `5` (`LEANROOT_MAX_TREE_DEPTH`).
- `agents/browser.md` (mirrored in `skills/leanroot/agents/browser.md`): text-only Chrome subagent isolating multi-step browser screenshots outside the main conversation context.
- Multi-harness plugin manifests (`.claude-plugin`, `.cursor-plugin`, `.codex-plugin`, `.antigravity-plugin`, `gemini-extension.json`, `hooks/hooks.json`) and Python `unittest` suite (`tests/test_leanroot.py`).

[0.1.0]: https://github.com/al-kilic/leanroot/releases/tag/v0.1.0
