<div align="center">
  <img src="assets/banner.svg" alt="Leanroot: measure and cut token, latency, and context waste in coding agents" width="100%">

  <p>
    <a href="https://skills.sh/al-kilic/leanroot"><img src="https://skills.sh/b/al-kilic/leanroot" alt="skills.sh"></a>
    <a href="https://github.com/al-kilic/leanroot/actions/workflows/test.yml"><img src="https://img.shields.io/github/actions/workflow/status/al-kilic/leanroot/test.yml?style=flat&logo=github&label=tests" alt="Tests"></a>
    <a href="https://www.python.org"><img src="https://img.shields.io/badge/python-3.9%2B-3776AB?style=flat&logo=python&logoColor=white" alt="Python 3.9+"></a>
    <a href="skills/leanroot/scripts/usage_report.py"><img src="https://img.shields.io/badge/pip%20dependencies-0%20(stdlib)-0d9488?style=flat" alt="Zero pip dependencies"></a>
    <a href="https://agentskills.io"><img src="https://img.shields.io/badge/spec-Agent%20Skills-0f172a?style=flat" alt="Agent Skills standard"></a>
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue?style=flat" alt="MIT License"></a>
  </p>

  <p>
    <a href="#quickstart-30-seconds">Quickstart</a> &middot;
    <a href="#what-one-cleanup-found">Measured Impact</a> &middot;
    <a href="#how-it-works">How It Works</a> &middot;
    <a href="#install-everywhere">Install Everywhere</a> &middot;
    <a href="#usage-report-cli">Report CLI</a> &middot;
    <a href="#guardrails-hooks--browser-subagent">Hooks &amp; Subagent</a> &middot;
    <a href="#faq">FAQ</a> &middot;
    <a href="#limits-plainly-stated">Limits</a> &middot;
    <a href="#author--links">Author</a>
  </p>
</div>

**Measure and cut token, latency, and context waste in AI coding agents.**

Leanroot teaches Claude Code, Antigravity, Gemini CLI, Codex, and other [Agent Skills](https://agentskills.io) (`SKILL.md`) harnesses where tokens, startup time, and context actually go, ships a zero-dependency local transcript report that proves it on your own machine, and provides optional hooks plus a text-only browser subagent to keep bloat down automatically.

Measure first, then cut. My first guess was that installed skills were the big cost. They weren't. Screenshots and one broken MCP server were.

<p align="center">
  <img src="assets/terminal.svg" alt="Leanroot usage_report.py terminal output preview" width="100%">
</p>

---

## Quickstart (30 seconds)

Install with the [skills CLI](https://github.com/vercel-labs/skills):

```bash
npx skills add al-kilic/leanroot
```

Or install as a **Claude Code plugin** (wires the skill, `PreToolUse` screenshot cap hooks, and `browser` subagent together in one step):

```text
/plugin marketplace add al-kilic/leanroot
/plugin install leanroot@leanroot-marketplace
```

Run your 30-day local audit right now (requires Python 3.9+, zero `pip` packages, nothing leaves your machine):

```bash
python3 ~/.claude/skills/leanroot/scripts/usage_report.py --days 30 --save ~/.cache/leanroot-before.json
python3 ~/.claude/skills/leanroot/scripts/usage_report.py --days 30 --html /tmp/leanroot-report.html
```

---

## What One Cleanup Found

Measured on one real setup (solo founder, several active repos, Claude Code as primary builder, Antigravity as research and relief harness) over 30 days of local transcripts:

<p align="center">
  <img src="assets/cleanup-chart.svg" alt="Measured 30-day cleanup impact chart" width="100%">
</p>

| What | Before | After |
|---|---|---|
| Active MCP servers in the main project | 13 | **5** (all actually called in the last 30 days) |
| Broken MCP server (`✘`) | 1, adding a **~30 s timeout** to every session start | **0** |
| Skills listed in a second harness (Antigravity) | 76 | **25** (disabled an unused bundled plugin) |
| 13 three.js skills, always-on listing cost | ~950 tokens | **~60 tokens** (bundled into 1 index skill, topics read on demand) |
| Browser tool calls in 30 days | ~3,050 | Baseline saved; re-measured with `--diff` |
| Screenshots in 30 days | ~1,360 | Capped at scale `0.5` + isolated in `agents/browser.md` |

The most visited domain in the browser log was `localhost`. That is app QA, and a deterministic Playwright check runs it faster at zero token cost.

---

## How It Works

<p align="center">
  <img src="assets/architecture.svg" alt="Leanroot 3-step measure, guard, and diff workflow" width="100%">
</p>

```text
leanroot/
  skills/leanroot/
    SKILL.md                   7-step rules: measure, browser, MCP, skills, cache/subagents, memory, diff
    scripts/usage_report.py    local multi-harness transcript audit (terminal, --json, --diff, --html)
    hooks/cap-screenshot.py    PreToolUse hook: clamps browser screenshots at scale 0.5
    hooks/cap-read-page.py     optional PreToolUse hook: caps full-page DOM tree reads at depth 5
    agents/browser.md          text-only Chrome subagent: screenshots expire when the subagent finishes
  hooks/hooks.json             auto-wired when installed via Claude Code `/plugin install`
  agents/browser.md            auto-discovered when installed via Claude Code `/plugin install`
```

See [`examples/sample-report.md`](examples/sample-report.md) for a complete sample report.

---

## Install Everywhere

| Channel | Command |
|---|---|
| **[skills.sh](https://skills.sh/al-kilic/leanroot)** | `npx skills add al-kilic/leanroot` |
| **Claude Code Plugin** | `/plugin marketplace add al-kilic/leanroot` then `/plugin install leanroot@leanroot-marketplace` |
| **Cursor** | `npx skills add al-kilic/leanroot` (not yet in the Cursor marketplace) |
| **OpenAI Codex** | `npx skills add al-kilic/leanroot` (not yet in the Codex plugin directory) |
| **Google Antigravity** | `agy plugin install https://github.com/al-kilic/leanroot` |
| **Gemini CLI** | `gemini extensions install https://github.com/al-kilic/leanroot` |

_Tested on 2026-12-09 by installing from GitHub: `npx skills add`, the Claude Code plugin (`/plugin marketplace add` + `/plugin install`), and Antigravity (`agy plugin install`). Gemini CLI, Cursor, and Codex are not tested yet because those tools were not available to the author; the Gemini command follows its documented extension format. Open an issue if one fails._
| **Manual Clone** | `git clone https://github.com/al-kilic/leanroot.git && ln -s "$PWD/leanroot/skills/leanroot" ~/.claude/skills/leanroot` |

---

## Usage Report CLI

`usage_report.py` scans local transcripts across four harnesses automatically (`~/.claude/projects/*/*.jsonl`, `~/.gemini/antigravity*/brain/*/.system_generated/logs/transcript.jsonl`, `~/.gemini/tmp/*/chats/*.json`, and `~/.codex/sessions/**/*.jsonl`):

```bash
# Default 30-day audit across all detected harnesses
python3 ~/.claude/skills/leanroot/scripts/usage_report.py --days 30

# Filter to one repo or one harness
python3 ~/.claude/skills/leanroot/scripts/usage_report.py --days 30 --project my-app --harness claude

# Compare today's 30-day window against an earlier snapshot
python3 ~/.claude/skills/leanroot/scripts/usage_report.py --days 30 --diff ~/.cache/leanroot-before.json

# Generate a self-contained dark/light HTML report (redact external domains for sharing)
python3 ~/.claude/skills/leanroot/scripts/usage_report.py --days 30 --redact-domains --html report.html
```

| Flag | Purpose |
|---|---|
| `--days N` | Lookback window in days (default `30`). |
| `--project SUBSTR` | Filter transcript paths containing `SUBSTR`. |
| `--harness NAME` | `all` (default), `claude`, `antigravity`, `gemini`, or `codex`. |
| `--save FILE.json` | Save aggregate metrics (counts only, never raw prompt text) for before/after tracking. |
| `--diff BEFORE.json` | Print a Before vs After delta table against a saved snapshot. |
| `--html FILE.html` | Write a zero-dependency visual HTML dashboard with inline charts and top actions. |
| `--redact-domains` | Keep `localhost` / `127.0.0.1` visible while masking external domains as `site-N.redacted`. |
| `--no-mcp-list` | Skip cross-checking live `claude mcp list` health. |
| `--json` | Emit structured JSON to stdout. |

---

## Guardrails: Hooks & Browser Subagent

If you installed Leanroot via `npx skills` or `git clone` rather than `/plugin install`, you can enable the guardrails selectively:

### 1. Screenshot & DOM-tree cap hooks (`~/.claude/settings.json`)

Every full-scale browser screenshot stays in conversation history and gets re-sent on every later turn. Adding [`examples/settings.hooks.json`](examples/settings.hooks.json) clamps `screenshot` calls at `scale: 0.5` (leaving `zoom` untouched for detail) and caps accidental full-page `read_page` dumps at `depth: 5`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "mcp__claude-in-chrome__computer|mcp__claude-in-chrome__browser_batch",
        "hooks": [{ "type": "command", "command": "python3 ~/.claude/skills/leanroot/hooks/cap-screenshot.py", "timeout": 5 }]
      },
      {
        "matcher": "mcp__claude-in-chrome__read_page",
        "hooks": [{ "type": "command", "command": "python3 ~/.claude/skills/leanroot/hooks/cap-read-page.py", "timeout": 5 }]
      }
    ]
  }
}
```

Override defaults anytime with `LEANROOT_MAX_SCALE=0.4` or `LEANROOT_MAX_TREE_DEPTH=6`.

### 2. Text-only browser subagent

```bash
mkdir -p ~/.claude/agents
cp ~/.claude/skills/leanroot/agents/browser.md ~/.claude/agents/
```

Multi-step browser jobs (dashboards, admin checks, QA click-throughs) then run in an isolated subagent context. Its base64 screenshots die with the subagent; your main coding session receives a concise text report.

---

## Cross-Harness Compatibility

| Harness | `SKILL.md` rules | `usage_report.py` transcript audit | `PreToolUse` hooks | Isolated `browser.md` subagent |
|---|:---:|:---:|:---:|:---:|
| **Claude Code** | Yes | Yes (`~/.claude/projects/`) | Yes (`hooks.json`) | Yes (`agents/browser.md`) |
| **Google Antigravity** | Yes | Yes (`~/.gemini/antigravity*/brain/`) | Manual / native rules | Via native subagents |
| **Gemini CLI** | Yes | Yes (`~/.gemini/tmp/*/chats/`) | No | No |
| **OpenAI Codex CLI** | Yes | Yes (`~/.codex/sessions/`) | No | No |
| **Cursor / OpenCode** | Yes | Via shared Claude/Codex logs | No | No |

---

## How Leanroot Compares to Usage Trackers

| Tool | Primary question answered | Dependencies | Active waste prevention? |
|---|---|---|---|
| **`ccusage`** | "How many tokens and dollars did I spend today?" | Node (`npx`) | No (accounting only) |
| **`Claude-Code-Usage-Monitor`** | "When will my 5-hour quota window run out?" | Python (`uv` / `rich`) | No (rate-limit pacing) |
| **`sniffly`** | "What do my session charts look like in a local web app?" | Python (`pip` / `litellm`) | No (analytics server) |
| **Leanroot** | **"Which idle/broken MCP servers, screenshot loops, cache misses, and unused skills caused the waste, and how do we cap them?"** | **Python 3.9+ stdlib (0 deps)** | **Yes** (`SKILL.md` + `PreToolUse` hooks + `browser.md` subagent) |

Use `ccusage` for billing totals; use **Leanroot** to find and cut what burned them.

---

## FAQ

<details>
<summary><strong>Does <code>usage_report.py</code> upload anything or store my prompts in <code>--save</code>?</strong></summary>
<p>No. Everything runs offline using the Python standard library. JSON snapshots written by <code>--save</code> contain only aggregate integer counters, domain hostnames (which you can mask with <code>--redact-domains</code>), and server/skill names. Raw user prompts and code are never copied.</p>
</details>

<details>
<summary><strong>Why check prompt-cache hit rate?</strong></summary>
<p>In healthy coding-agent sessions, 80% to 95% of prompt tokens are cheap cache reads. When a hook or dynamic rule injects a changing timestamp or mutates prefix text on every turn, cache hit rate collapses and quota burns several times faster.</p>
</details>

---

## Limits (Plainly Stated)

- **`PreToolUse` input-rewriting hooks target Claude Code (`claude-in-chrome`).** Other harnesses benefit from `SKILL.md` and `usage_report.py`, and Playwright MCP users should prefer text snapshots or `@playwright/cli` where screenshots are hardcoded in server responses.
- **Idle/broken MCP detection uses `claude mcp list`.** On machines without the `claude` CLI in `PATH` (or when `--no-mcp-list` is passed), `usage_report.py` still reports all MCP calls from transcripts but skips live server health checks.
- **Transcript schemas are undocumented internal files.** Harnesses occasionally adjust their local JSONL layout; open an issue if a newer CLI build changes a field name.

---

## Sibling Project: Taproot

Leanroot covers operational habits, screenshots, and MCP bloat. If `usage_report.py` shows dozens of unused always-on skills taxing every turn (or hitting Claude Code's 1% skill-listing truncation cap), [**Taproot**](https://github.com/al-kilic/taproot) (start with the read-only `npx taproot-skills doctor`; `hide` edits your skill files, so preview it with `--dry-run` first) puts one ~90-token router skill in front of all of them with `< 50 ms` local BM25 search.

---

## Author & Links

Built by **[Alan Kilic](https://alankilic.com)** ([@al-kilic](https://github.com/al-kilic)), solo founder and developer building privacy-first, open-source developer tools and software.

- **Directory & Install:** [skills.sh (`al-kilic/leanroot`)](https://skills.sh/al-kilic/leanroot) &middot; [GitHub (`al-kilic/leanroot`)](https://github.com/al-kilic/leanroot)
- **Project Docs:** [Changelog](CHANGELOG.md) &middot; [Contributing](CONTRIBUTING.md) &middot; [Security Policy](SECURITY.md) &middot; [Code of Conduct](CODE_OF_CONDUCT.md)
- **Community & Support:** [Issues](https://github.com/al-kilic/leanroot/issues) &middot; [Discussions](https://github.com/al-kilic/leanroot/discussions) &middot; [Sibling Repo: Taproot](https://github.com/al-kilic/taproot)
- **License:** [MIT](LICENSE) - Copyright (c) 2026 [Alan Kilic](https://alankilic.com)
