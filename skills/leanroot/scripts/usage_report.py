#!/usr/bin/env python3
"""Local usage and context-waste report for AI coding agents.

Reads local session transcripts (Claude Code, Google Antigravity, Gemini CLI,
and OpenAI Codex CLI) with zero network calls and zero external dependencies.
Reports:
- Token and prompt-cache hit rate (catches cache-busting hooks)
- MCP calls per server, plus configured-but-idle and failing (`claude mcp list`) servers
- Browser actions with screenshot counts, inline text volume (KB), and repeated sites
- Skills invoked vs always-on skills installed on disk (unused listing token tax)
- Optional JSON snapshot (`--save`), before/after comparison (`--diff`), and visual HTML (`--html`)

Usage:
  python3 usage_report.py [--days 30] [--project SUBSTRING] [--harness all|claude|antigravity|gemini|codex]
                          [--save baseline.json] [--diff baseline.json] [--html report.html] [--json]
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import glob
import html
import json
import math
import os
import re
import subprocess
import sys
import time
from typing import Any, Dict, Iterable, List, Optional, Tuple

BROWSER_SERVER_HINTS = ("chrome", "browser", "playwright", "puppeteer", "devtools")
URL_RE = re.compile(r"^https?://([^/?#]+)", re.IGNORECASE)
SKILL_PATH_RE = re.compile(r"(?:^|[/\\])skills[/\\]([^/\\]+)[/\\]SKILL\.md$", re.IGNORECASE)


def _unquote_json_val(val: Any) -> Any:
    """Antigravity compact logs sometimes encode arg values as JSON strings."""
    if not isinstance(val, str):
        return val
    s = val.strip()
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "{" and s[-1] == "}") or (s[0] == "[" and s[-1] == "]")):
        try:
            return json.loads(s)
        except Exception:
            return val
    return val


def _extract_host(url: Any) -> Optional[str]:
    if not isinstance(url, str):
        return None
    m = URL_RE.match(url.strip())
    return m.group(1).lower() if m else None


def _is_browser_server(server: str) -> bool:
    low = server.lower()
    return any(h in low for h in BROWSER_SERVER_HINTS)


def discover_transcripts(
    harness: str = "all",
    days: int = 30,
    project: str = "",
    transcripts_dirs: Optional[List[str]] = None,
) -> List[Tuple[str, str]]:
    """Return list of (harness_name, file_path) modified within `days`."""
    cutoff = time.time() - max(days, 0) * 86400
    proj_low = project.lower()
    found: List[Tuple[str, str]] = []
    seen = set()

    def _consider(tag: str, path: str) -> None:
        real = os.path.realpath(path)
        if real in seen or not os.path.isfile(real):
            return
        try:
            if os.path.getmtime(real) < cutoff:
                return
        except OSError:
            return
        if proj_low and proj_low not in path.lower() and proj_low not in real.lower():
            return
        seen.add(real)
        found.append((tag, path))

    if transcripts_dirs:
        for base in transcripts_dirs:
            exp = os.path.expanduser(base)
            if os.path.isfile(exp):
                _consider(harness if harness != "all" else "auto", exp)
                continue
            for root, _dirs, files in os.walk(exp):
                for fn in files:
                    if fn.endswith(".jsonl") or fn.endswith(".json"):
                        if fn == "transcript_full.jsonl":
                            continue
                        _consider(harness if harness != "all" else "auto", os.path.join(root, fn))
        return sorted(found, key=lambda x: x[1])

    patterns: List[Tuple[str, str]] = []
    if harness in ("all", "claude"):
        patterns.append(("claude", "~/.claude/projects/*/*.jsonl"))
    if harness in ("all", "antigravity"):
        patterns.append(("antigravity", "~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl"))
        patterns.append(("antigravity", "~/.gemini/antigravity-cli/brain/*/.system_generated/logs/transcript.jsonl"))
    if harness in ("all", "codex"):
        patterns.append(("codex", "~/.codex/sessions/**/*.jsonl"))
    if harness in ("all", "gemini"):
        patterns.append(("gemini", "~/.gemini/tmp/*/chats/*.json"))

    for tag, pat in patterns:
        for p in glob.glob(os.path.expanduser(pat), recursive=True):
            _consider(tag, p)

    return sorted(found, key=lambda x: x[1])


class _Accumulator:
    def __init__(self) -> None:
        self.sessions_by_harness: collections.Counter[str] = collections.Counter()
        self.mcp: collections.Counter[str] = collections.Counter()
        self.browser: collections.Counter[str] = collections.Counter()
        self.btext: collections.Counter[str] = collections.Counter()
        self.shots: collections.Counter[str] = collections.Counter()
        self.skills: collections.Counter[str] = collections.Counter()
        self.sites: collections.Counter[str] = collections.Counter()
        self.subagents: collections.Counter[str] = collections.Counter()
        self.input_tokens = 0
        self.cache_read_tokens = 0
        self.cache_write_tokens = 0
        self.output_tokens = 0

    def record_skill_path(self, candidate: Any) -> None:
        if not isinstance(candidate, str):
            return
        m = SKILL_PATH_RE.search(candidate)
        if m:
            name = m.group(1)
            if name != "taproot":
                self.skills[name] += 1

    def record_mcp_call(self, server: str, action: str, inp: Dict[str, Any], tool_id: Optional[str], pending: Dict[str, str]) -> None:
        self.mcp[server] += 1
        if not _is_browser_server(server):
            return
        act = action
        if act == "computer" and inp.get("action"):
            act = f"computer:{inp.get('action')}"
        self.browser[act] += 1
        if tool_id:
            pending[tool_id] = act
        if act == "computer:screenshot" or "screenshot" in act.lower():
            # For harnesses that do not emit Anthropic tool_result image blocks,
            # ensure explicit screenshot calls are still counted if no tool_result overrides.
            pass
        if (act.endswith("navigate") or act.endswith("goto") or "url" in inp) and isinstance(inp.get("url"), str):
            host = _extract_host(inp["url"])
            if host:
                self.sites[host] += 1
        if act == "browser_batch" and isinstance(inp.get("actions"), list):
            for sub in inp["actions"]:
                if not isinstance(sub, dict):
                    continue
                sub_name = str(sub.get("name", "")).split("__")[-1]
                sub_inp = sub.get("input") if isinstance(sub.get("input"), dict) else {}
                if sub_name == "computer" and sub_inp.get("action"):
                    sub_name = f"computer:{sub_inp.get('action')}"
                if sub_name:
                    self.browser[f"batch->{sub_name}"] += 1
                if isinstance(sub_inp.get("url"), str):
                    host = _extract_host(sub_inp["url"])
                    if host:
                        self.sites[host] += 1


def _parse_claude_or_jsonl_line(obj: Dict[str, Any], acc: _Accumulator, pending: Dict[str, str]) -> Optional[str]:
    # 1. Antigravity transcript.jsonl format
    if "step_index" in obj and obj.get("source") in ("MODEL", "USER_EXPLICIT", "SYSTEM"):
        if obj.get("type") == "PLANNER_RESPONSE":
            acc.input_tokens += int(obj.get("input_tokens") or 0)
            acc.cache_read_tokens += int(obj.get("cache_read_tokens") or 0)
            acc.output_tokens += int(obj.get("output_tokens") or 0)
            for tc in obj.get("tool_calls") or []:
                if not isinstance(tc, dict):
                    continue
                tname = str(tc.get("name") or "")
                raw_args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
                args = {k: _unquote_json_val(v) for k, v in raw_args.items()}
                if tname == "call_mcp_tool":
                    srv = str(args.get("ServerName") or "unknown")
                    tool = str(args.get("ToolName") or "call")
                    inner = args.get("Arguments") if isinstance(args.get("Arguments"), dict) else {}
                    acc.record_mcp_call(srv, tool, inner, None, pending)
                    if _is_browser_server(srv) and "screenshot" in tool.lower():
                        acc.shots[tool] += 1
                elif tname == "invoke_subagent":
                    acc.subagents[str(args.get("TypeName") or "subagent")] += 1
                elif tname == "read_file":
                    acc.record_skill_path(args.get("Path"))
                elif "browser" in tname.lower():
                    acc.browser[tname] += 1
                    if "screenshot" in tname.lower():
                        acc.shots[tname] += 1
                    host = _extract_host(args.get("Url") or args.get("url"))
                    if host:
                        acc.sites[host] += 1
        return "antigravity"

    # 2. OpenAI Codex CLI session JSONL format
    if obj.get("type") in ("event_msg", "response_item"):
        payload = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
        ptype = payload.get("type")
        if ptype == "token_count":
            info = (payload.get("info") or {}).get("last_token_usage") or {}
            if isinstance(info, dict):
                acc.input_tokens += int(info.get("input_tokens") or 0)
                acc.cache_read_tokens += int(info.get("cached_input_tokens") or 0)
                acc.output_tokens += int(info.get("output_tokens") or 0)
        elif ptype in ("function_call", "custom_tool_call"):
            tname = str(payload.get("name") or "")
            raw_args = payload.get("arguments")
            inp: Dict[str, Any] = {}
            if isinstance(raw_args, str):
                try:
                    parsed = json.loads(raw_args)
                    if isinstance(parsed, dict):
                        inp = parsed
                except Exception:
                    pass
            elif isinstance(raw_args, dict):
                inp = raw_args
            if tname.startswith("mcp__"):
                parts = tname.split("__")
                srv = parts[1] if len(parts) > 1 else "mcp"
                act = parts[-1]
                acc.record_mcp_call(srv, act, inp, None, pending)
                if _is_browser_server(srv) and ("screenshot" in act.lower() or inp.get("action") == "screenshot"):
                    key = f"computer:{inp.get('action')}" if act == "computer" and inp.get("action") else act
                    acc.shots[key] += 1
            for v in inp.values():
                acc.record_skill_path(v)
        return "codex"

    # 3. Claude Code JSONL format
    msg = obj.get("message")
    if isinstance(msg, dict):
        usage = msg.get("usage")
        if isinstance(usage, dict):
            acc.input_tokens += int(usage.get("input_tokens") or 0)
            acc.cache_read_tokens += int(usage.get("cache_read_input_tokens") or 0)
            acc.cache_write_tokens += int(usage.get("cache_creation_input_tokens") or 0)
            acc.output_tokens += int(usage.get("output_tokens") or 0)
        content = msg.get("content")
        if isinstance(content, list):
            for b in content:
                if not isinstance(b, dict):
                    continue
                btype = b.get("type")
                if btype == "tool_use":
                    n = str(b.get("name") or "")
                    inp = b.get("input") if isinstance(b.get("input"), dict) else {}
                    if n == "Skill":
                        sk = str(inp.get("skill") or inp.get("command") or "?").lstrip("/")
                        acc.skills[sk] += 1
                    elif n in ("Task", "Agent"):
                        acc.subagents[str(inp.get("subagent_type") or "subagent")] += 1
                    elif n == "Read":
                        acc.record_skill_path(inp.get("file_path"))
                    elif n.startswith("mcp__"):
                        parts = n.split("__")
                        server = parts[1] if len(parts) > 1 else "mcp"
                        act = parts[-1]
                        acc.record_mcp_call(server, act, inp, str(b.get("id") or ""), pending)
                elif btype == "tool_result" and b.get("tool_use_id") in pending:
                    act = pending[str(b["tool_use_id"])]
                    cc = b.get("content")
                    items = cc if isinstance(cc, list) else [{"type": "text", "text": str(cc or "")}]
                    for x in items:
                        if not isinstance(x, dict):
                            continue
                        if x.get("type") == "image":
                            acc.shots[act] += 1
                        elif x.get("type") == "text":
                            acc.btext[act] += len(str(x.get("text") or ""))
        return "claude"

    return None


def _parse_gemini_chat_json(data: Dict[str, Any], acc: _Accumulator, pending: Dict[str, str]) -> None:
    messages = data.get("messages")
    if not isinstance(messages, list):
        return
    for m in messages:
        if not isinstance(m, dict):
            continue
        toks = m.get("tokens")
        if isinstance(toks, dict):
            acc.input_tokens += int(toks.get("input") or 0)
            acc.cache_read_tokens += int(toks.get("cached") or 0)
            acc.output_tokens += int(toks.get("output") or 0)
        for tc in m.get("toolCalls") or []:
            if not isinstance(tc, dict):
                continue
            tname = str(tc.get("name") or "")
            args = tc.get("args") if isinstance(tc.get("args"), dict) else {}
            if tname == "activate_skill" and args.get("name"):
                acc.skills[str(args["name"])] += 1
            elif tname.startswith("mcp__"):
                parts = tname.split("__")
                acc.record_mcp_call(parts[1], parts[-1], args, None, pending)
            for v in args.values():
                acc.record_skill_path(v)


def parse_transcript_file(filepath: str, harness_hint: str, acc: _Accumulator) -> None:
    pending: Dict[str, str] = {}
    detected = harness_hint if harness_hint != "auto" else None

    if filepath.endswith(".json"):
        try:
            with open(filepath, "r", encoding="utf-8", errors="ignore") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                _parse_gemini_chat_json(data, acc, pending)
                detected = detected or "gemini"
        except Exception:
            return
        acc.sessions_by_harness[detected or "gemini"] += 1
        return

    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                if "{" not in line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if isinstance(obj, dict):
                    kind = _parse_claude_or_jsonl_line(obj, acc, pending)
                    if kind and not detected:
                        detected = kind
    except OSError:
        return

    acc.sessions_by_harness[detected or "claude"] += 1


def parse_mcp_list_output(stdout: str, used_mcp: Iterable[str]) -> Dict[str, List[str]]:
    conf: List[str] = []
    broken: List[str] = []
    for line in stdout.splitlines():
        if " - " in line and ("✔" in line or "✘" in line or "!" in line):
            name = line.split(":")[0].strip()
            if name:
                conf.append(name)
                if "✘" in line:
                    broken.append(name)

    def _norm(s: str) -> str:
        return s.replace("claude_ai_", "claude.ai ").replace("_", " ").lower().strip()

    used_norm = {_norm(s) for s in used_mcp}
    used_bare = {u.replace("claude.ai ", "") for u in used_norm}
    idle = [
        s for s in conf
        if _norm(s) not in used_norm and _norm(s).replace("claude.ai ", "") not in used_bare
    ]
    return {"configured": conf, "idle": idle, "broken": broken}


def check_live_mcp_servers(used_mcp: Iterable[str], enabled: bool = True) -> Dict[str, List[str]]:
    if not enabled:
        return {"configured": [], "idle": [], "broken": []}
    try:
        out = subprocess.run(
            ["claude", "mcp", "list"],
            capture_output=True,
            text=True,
            timeout=30,
        ).stdout
        return parse_mcp_list_output(out, used_mcp)
    except Exception:
        return {"configured": [], "idle": [], "broken": []}


def scan_installed_skills(skills_dirs: Optional[List[str]], used_skills: collections.Counter[str]) -> Dict[str, Any]:
    roots = skills_dirs if skills_dirs is not None else [
        "~/.claude/skills",
        "~/.agents/skills",
        "~/.gemini/config/skills",
        "~/.codex/skills",
    ]
    seen_names = set()
    total_installed = 0
    active_listed: List[Tuple[str, int]] = []

    for r in roots:
        exp = os.path.expanduser(r)
        if not os.path.isdir(exp):
            continue
        try:
            entries = sorted(os.listdir(exp))
        except OSError:
            continue
        for entry in entries:
            if entry.startswith("."):
                continue
            skill_md = os.path.join(exp, entry, "SKILL.md")
            if not os.path.isfile(skill_md):
                continue
            try:
                with open(skill_md, "r", encoding="utf-8", errors="ignore") as fh:
                    text = fh.read(16384)
            except OSError:
                continue
            name = entry
            desc = ""
            manual_only = False
            if text.startswith("---"):
                end = text.find("\n---", 3)
                if end > 0:
                    front = text[3:end]
                    m_name = re.search(r"^name\s*:\s*(.+)$", front, re.MULTILINE)
                    if m_name:
                        name = m_name.group(1).strip().strip("\"'")
                    m_desc = re.search(r"^description\s*:\s*(.+)$", front, re.MULTILINE)
                    if m_desc:
                        desc = m_desc.group(1).strip().strip("\"'")
                    if re.search(r"^disable-model-invocation\s*:\s*true\b", front, re.MULTILINE):
                        manual_only = True
            if name in seen_names:
                continue
            seen_names.add(name)
            total_installed += 1
            if not manual_only:
                est_tokens = math.ceil(len(f"- {name}: {desc}") / 4)
                active_listed.append((name, max(est_tokens, 12)))

    used_keys = {k.split(":")[-1] for k in used_skills} | set(used_skills.keys())
    unused = [(n, tok) for (n, tok) in active_listed if n not in used_keys and n != "taproot"]
    return {
        "total_installed": total_installed,
        "active_listed_count": len(active_listed),
        "active_listed_tokens": sum(t for _, t in active_listed),
        "unused_listed_count": len(unused),
        "unused_listed_tokens": sum(t for _, t in unused),
        "unused_sample": [n for n, _ in sorted(unused, key=lambda x: -x[1])[:12]],
    }


def _redact_sites(sites: collections.Counter[str]) -> collections.Counter[str]:
    out: collections.Counter[str] = collections.Counter()
    idx = 1
    for host, count in sites.most_common():
        base = host.split(":")[0]
        if base in ("localhost", "127.0.0.1", "0.0.0.0", "[::1]"):
            out[host] += count
        else:
            out[f"site-{idx}.redacted"] += count
            idx += 1
    return out


def build_recommendations(rep: Dict[str, Any]) -> List[str]:
    recs: List[str] = []
    broken = rep["mcp_health"]["broken"]
    idle = rep["mcp_health"]["idle"]
    shots = rep["screenshots_total"]
    sites = rep["sites"]
    sk_audit = rep["skills_audit"]
    tok = rep["tokens"]

    if broken:
        recs.append(
            f"Fix or disable {len(broken)} failing MCP server(s) ({', '.join(broken[:4])}): "
            "each broken server can add a ~30 s startup timeout to every session."
        )
    if shots >= 20:
        recs.append(
            f"Cut screenshot accumulation ({shots} screenshots in this window; every screenshot stays in history and is re-sent on later turns): "
            "enable hooks/cap-screenshot.py (scale 0.5) and delegate >3-step browser flows to agents/browser.md."
        )
    if sites:
        top_host, top_count = next(iter(sites.items()))
        if top_count >= 12 or (top_host.startswith(("localhost", "127.0.0.1")) and top_count >= 5):
            recs.append(
                f"Automate repeated browser visits to {top_host} ({top_count} navigations): "
                "a local Playwright check or curl/API script runs faster at 0 token cost."
            )
    if idle:
        recs.append(
            f"Disable {len(idle)} configured MCP server(s) with 0 calls in this window ({', '.join(idle[:5])}) "
            "per project via `/mcp` so their schemas and handshakes stop loading unconditionally."
        )
    if sk_audit["unused_listed_count"] >= 12 or sk_audit["unused_listed_tokens"] >= 1200:
        recs.append(
            f"Route or bundle {sk_audit['unused_listed_count']} unused always-on skills "
            f"(~{sk_audit['unused_listed_tokens']:,} listing tokens every session): "
            "run `npx taproot-skills hide --hint ~/.claude/CLAUDE.md` to put one ~90-token router in front of them."
        )
    if tok["total_prompt_tokens"] >= 50000 and tok["cache_hit_pct"] < 60.0:
        recs.append(
            f"Prompt-cache hit rate is low ({tok['cache_hit_pct']:.1f}%): "
            "check for hooks or dynamic system-prompt files that mutate timestamps or plan text on every turn."
        )
    if not recs:
        recs.append("Setup looks lean: no failing MCP servers, low screenshot volume, and healthy skill listing budget.")
    return recs[:3]


def generate_report(
    days: int = 30,
    project: str = "",
    harness: str = "all",
    transcripts_dirs: Optional[List[str]] = None,
    skills_dirs: Optional[List[str]] = None,
    run_mcp_list: bool = True,
    redact_domains: bool = False,
) -> Dict[str, Any]:
    files = discover_transcripts(harness=harness, days=days, project=project, transcripts_dirs=transcripts_dirs)
    acc = _Accumulator()
    for tag, path in files:
        parse_transcript_file(path, tag, acc)

    sites_counter = _redact_sites(acc.sites) if redact_domains else acc.sites
    total_prompt = acc.input_tokens + acc.cache_read_tokens + acc.cache_write_tokens
    cache_pct = (100.0 * acc.cache_read_tokens / total_prompt) if total_prompt > 0 else 0.0

    mcp_health = check_live_mcp_servers(acc.mcp.keys(), enabled=run_mcp_list)
    skills_audit = scan_installed_skills(skills_dirs, acc.skills)

    rep: Dict[str, Any] = {
        "schema_version": 1,
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "window_days": days,
        "project_filter": project,
        "harness_filter": harness,
        "sessions_total": sum(acc.sessions_by_harness.values()),
        "sessions_by_harness": dict(acc.sessions_by_harness.most_common()),
        "tokens": {
            "input_tokens": acc.input_tokens,
            "cache_read_tokens": acc.cache_read_tokens,
            "cache_write_tokens": acc.cache_write_tokens,
            "total_prompt_tokens": total_prompt,
            "output_tokens": acc.output_tokens,
            "cache_hit_pct": round(cache_pct, 1),
        },
        "mcp_calls": dict(acc.mcp.most_common()),
        "browser_calls": dict(acc.browser.most_common()),
        "browser_text_bytes": dict(acc.btext),
        "browser_images": dict(acc.shots),
        "screenshots_total": sum(acc.shots.values()),
        "browser_text_kb_total": sum(acc.btext.values()) // 1024,
        "sites": dict(sites_counter.most_common(25)),
        "skills_used": dict(acc.skills.most_common()),
        "subagents": dict(acc.subagents.most_common()),
        "mcp_health": mcp_health,
        "skills_audit": skills_audit,
        "recommendations": [],
    }
    rep["recommendations"] = build_recommendations(rep)
    return rep


def _fmt_delta(before: float, after: float, suffix: str = "", decimals: int = 0) -> str:
    diff = after - before
    if decimals:
        b_s = f"{before:,.{decimals}f}{suffix}"
        a_s = f"{after:,.{decimals}f}{suffix}"
        d_s = f"{diff:+,.{decimals}f}{suffix}"
    else:
        b_s = f"{int(before):,}{suffix}"
        a_s = f"{int(after):,}{suffix}"
        d_s = f"{int(diff):+,}{suffix}"
    return f"{b_s} -> {a_s} ({d_s})"


def compute_diff_rows(before: Dict[str, Any], after: Dict[str, Any]) -> List[Tuple[str, str, str, str]]:
    """Return rows of (Metric, Before, After, Delta)."""
    b_tok = before.get("tokens", {})
    a_tok = after.get("tokens", {})
    b_mcp = before.get("mcp_health", {})
    a_mcp = after.get("mcp_health", {})
    b_sk = before.get("skills_audit", {})
    a_sk = after.get("skills_audit", {})

    metrics = [
        ("Sessions scanned", before.get("sessions_total", 0), after.get("sessions_total", 0), "", 0),
        ("MCP tool calls", sum((before.get("mcp_calls") or {}).values()), sum((after.get("mcp_calls") or {}).values()), "", 0),
        ("Idle configured MCP servers", len(b_mcp.get("idle") or []), len(a_mcp.get("idle") or []), "", 0),
        ("Failing MCP servers", len(b_mcp.get("broken") or []), len(a_mcp.get("broken") or []), "", 0),
        ("Browser tool calls", sum((before.get("browser_calls") or {}).values()), sum((after.get("browser_calls") or {}).values()), "", 0),
        ("Screenshots captured", before.get("screenshots_total", 0), after.get("screenshots_total", 0), "", 0),
        ("Inline browser text", before.get("browser_text_kb_total", 0), after.get("browser_text_kb_total", 0), " KB", 0),
        ("Prompt-cache hit rate", b_tok.get("cache_hit_pct", 0.0), a_tok.get("cache_hit_pct", 0.0), "%", 1),
        ("Always-on listed skills", b_sk.get("active_listed_count", 0), a_sk.get("active_listed_count", 0), "", 0),
        ("Unused skill listing tax", b_sk.get("unused_listed_tokens", 0), a_sk.get("unused_listed_tokens", 0), " tok", 0),
    ]
    rows: List[Tuple[str, str, str, str]] = []
    for label, bv, av, suf, dec in metrics:
        diff = av - bv
        if dec:
            rows.append((label, f"{bv:,.{dec}f}{suf}", f"{av:,.{dec}f}{suf}", f"{diff:+,.{dec}f}{suf}"))
        else:
            rows.append((label, f"{int(bv):,}{suf}", f"{int(av):,}{suf}", f"{int(diff):+,}{suf}"))
    return rows


def format_markdown(rep: Dict[str, Any], diff_before: Optional[Dict[str, Any]] = None) -> str:
    lines: List[str] = []
    proj_note = f", project ~ {rep['project_filter']}" if rep["project_filter"] else ""
    harnesses = ", ".join(f"{k}: {v}" for k, v in rep["sessions_by_harness"].items()) or "none"
    lines.append(f"# Usage report: last {rep['window_days']} days, {rep['sessions_total']} sessions ({harnesses}){proj_note}")

    tok = rep["tokens"]
    if tok["total_prompt_tokens"] > 0 or tok["output_tokens"] > 0:
        lines.append("\n## Token and prompt-cache summary")
        lines.append(f"  Prompt tokens (total):  {tok['total_prompt_tokens']:,}")
        lines.append(f"  Cache read tokens:      {tok['cache_read_tokens']:,}  ({tok['cache_hit_pct']:.1f}% cache hit rate)")
        lines.append(f"  Uncached + cache write: {tok['input_tokens'] + tok['cache_write_tokens']:,}")
        lines.append(f"  Output tokens:          {tok['output_tokens']:,}")

    def _table(title: str, items: Dict[str, int], limit: int = 15, extra=None) -> None:
        lines.append(f"\n## {title}")
        if not items:
            lines.append("(none)")
            return
        for k, v in list(items.items())[:limit]:
            suffix = f"  {extra(k)}" if extra else ""
            lines.append(f"{v:7d}  {k}{suffix}")

    _table("MCP calls by server", rep["mcp_calls"], 15)

    btext = rep["browser_text_bytes"]
    bshots = rep["browser_images"]
    _table(
        "Browser calls by action",
        rep["browser_calls"],
        20,
        lambda k: (
            f"text {btext.get(k, 0) // 1024} KB, images {bshots.get(k, 0)}"
            if btext.get(k, 0) or bshots.get(k, 0)
            else ""
        ),
    )
    lines.append(f"\nScreenshots total: {rep['screenshots_total']}  (each stays in context for the rest of its session)")

    _table("Most visited sites (repeats are script candidates)", rep["sites"], 12)
    _table("Skills used", rep["skills_used"], 20)

    if rep["subagents"]:
        _table("Subagents spawned", rep["subagents"], 10)

    sk = rep["skills_audit"]
    if sk["total_installed"] > 0:
        lines.append("\n## Installed skills vs actual use")
        lines.append(
            f"- Installed skills found: {sk['total_installed']} "
            f"({sk['active_listed_count']} always-on in context, ~{sk['active_listed_tokens']:,} tokens/session)"
        )
        lines.append(
            f"- Unused always-on skills in this window: {sk['unused_listed_count']} "
            f"(~{sk['unused_listed_tokens']:,} tokens/session)"
        )
        if sk["unused_sample"]:
            lines.append(f"- Largest unused skills: {', '.join(sk['unused_sample'][:8])}")

    mcp_h = rep["mcp_health"]
    if mcp_h["configured"] or mcp_h["idle"]:
        lines.append("\n## Configured MCP servers with no calls in this window")
        lines.append("\n".join(f"- {s}" for s in mcp_h["idle"]) or "(none)")
    if mcp_h["broken"]:
        lines.append("\n## Failing MCP servers (each can cost a startup timeout every session)")
        lines.append("\n".join(f"- {s}" for s in mcp_h["broken"]))

    if diff_before is not None:
        lines.append(f"\n## Before vs after (compared against snapshot from {diff_before.get('generated_at', 'earlier')})")
        lines.append("| Metric | Before | After | Delta |")
        lines.append("|---|---:|---:|---:|")
        for label, bv, av, dv in compute_diff_rows(diff_before, rep):
            lines.append(f"| {label} | {bv} | {av} | {dv} |")

    lines.append("\n## Top actions to cut waste")
    for idx, rec in enumerate(rep["recommendations"], 1):
        lines.append(f"{idx}. {rec}")

    return "\n".join(lines)


def format_html(rep: Dict[str, Any], diff_before: Optional[Dict[str, Any]] = None) -> str:
    esc = html.escape
    tok = rep["tokens"]
    sk = rep["skills_audit"]
    mcp_h = rep["mcp_health"]

    def _bars(title: str, items: Dict[str, int], limit: int = 10, color: str = "#0d9488") -> str:
        entries = list(items.items())[:limit]
        if not entries:
            return f'<section class="card"><h2>{esc(title)}</h2><p class="muted">No calls recorded in this window.</p></section>'
        top = max(v for _, v in entries) or 1
        rows = []
        for k, v in entries:
            pct = max(int(round(100 * v / top)), 2)
            rows.append(
                f'<div class="bar-row"><div class="bar-label" title="{esc(k)}">{esc(k)}</div>'
                f'<div class="bar-track"><div class="bar-fill" style="width:{pct}%;background:{color}"></div></div>'
                f'<div class="bar-val">{v:,}</div></div>'
            )
        return f'<section class="card"><h2>{esc(title)}</h2>' + "".join(rows) + "</section>"

    diff_html = ""
    if diff_before is not None:
        trows = "".join(
            f"<tr><td>{esc(m)}</td><td class='num'>{esc(b)}</td><td class='num'>{esc(a)}</td><td class='num'><strong>{esc(d)}</strong></td></tr>"
            for m, b, a, d in compute_diff_rows(diff_before, rep)
        )
        diff_html = (
            "<section class='card full'><h2>Before vs After Cleanup</h2>"
            "<table><thead><tr><th>Metric</th><th class='num'>Before</th><th class='num'>After</th><th class='num'>Delta</th></tr></thead>"
            f"<tbody>{trows}</tbody></table></section>"
        )

    recs_html = "".join(f"<li>{esc(r)}</li>" for r in rep["recommendations"])
    harnesses = ", ".join(f"{k}: {v}" for k, v in rep["sessions_by_harness"].items()) or "none"

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Leanroot Usage Report ({rep['window_days']}d)</title>
<style>
  :root {{
    --bg: #f8fafc; --card: #ffffff; --border: #e2e8f0; --ink: #0f172a;
    --muted: #475569; --track: #f1f5f9; --accent: #0d9488; --warn: #d97706;
  }}
  @media (prefers-color-scheme: dark) {{
    :root {{
      --bg: #0b1116; --card: #111922; --border: #1e293b; --ink: #f1f5f9;
      --muted: #94a3b8; --track: #1e293b; --accent: #14b8a6; --warn: #f59e0b;
    }}
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; padding: 32px 20px; background: var(--bg); color: var(--ink); font: 14px/1.5 system-ui, -apple-system, sans-serif; }}
  .wrap {{ max-width: 980px; margin: 0 auto; }}
  header {{ margin-bottom: 24px; }}
  h1 {{ margin: 0 0 6px; font-size: 24px; letter-spacing: -0.02em; }}
  h2 {{ margin: 0 0 14px; font-size: 15px; letter-spacing: -0.01em; }}
  .muted {{ color: var(--muted); margin: 0; }}
  .stats {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 12px; margin-bottom: 18px; }}
  .stat {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 14px 16px; }}
  .stat .k {{ font-size: 12px; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; }}
  .stat .v {{ font-size: 24px; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); gap: 14px; }}
  .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 18px; }}
  .card.full {{ grid-column: 1 / -1; margin-bottom: 14px; }}
  .bar-row {{ display: grid; grid-template-columns: 170px 1fr 64px; align-items: center; gap: 10px; margin: 7px 0; }}
  .bar-label {{ overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; }}
  .bar-track {{ height: 10px; background: var(--track); border-radius: 5px; overflow: hidden; }}
  .bar-fill {{ height: 100%; border-radius: 5px; }}
  .bar-val, .num {{ text-align: right; font-variant-numeric: tabular-nums; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ padding: 8px 10px; border-bottom: 1px solid var(--border); text-align: left; }}
  ol {{ margin: 0; padding-left: 20px; }}
  li {{ margin: 6px 0; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>Leanroot Usage Report</h1>
    <p class="muted">Last {rep['window_days']} days | {rep['sessions_total']} sessions ({esc(harnesses)}) | Generated {esc(rep['generated_at'])} (100% local)</p>
  </header>

  <div class="stats">
    <div class="stat"><div class="k">Sessions</div><div class="v">{rep['sessions_total']:,}</div></div>
    <div class="stat"><div class="k">Prompt-Cache Hit</div><div class="v">{tok['cache_hit_pct']:.1f}%</div></div>
    <div class="stat"><div class="k">Screenshots</div><div class="v">{rep['screenshots_total']:,}</div></div>
    <div class="stat"><div class="k">Idle / Broken MCP</div><div class="v">{len(mcp_h['idle'])} / {len(mcp_h['broken'])}</div></div>
    <div class="stat"><div class="k">Unused Skill Tax</div><div class="v">{sk['unused_listed_tokens']:,} tok</div></div>
  </div>

  <section class="card full">
    <h2>Top Actions to Cut Waste</h2>
    <ol>{recs_html}</ol>
  </section>

  {diff_html}

  <div class="grid">
    {_bars("MCP Calls by Server", rep["mcp_calls"], 10, "#0d9488")}
    {_bars("Browser Calls by Action", rep["browser_calls"], 10, "#d97706")}
    {_bars("Most Visited Sites (Script Candidates)", rep["sites"], 10, "#2563eb")}
    {_bars("Skills Used", rep["skills_used"], 10, "#059669")}
  </div>
</div>
</body>
</html>
"""


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Local usage and waste report across AI coding agent transcripts.")
    ap.add_argument("--days", type=int, default=30, help="Lookback window in days (default: 30)")
    ap.add_argument("--project", default="", help="Substring filter on session file path")
    ap.add_argument(
        "--harness",
        choices=["all", "claude", "antigravity", "gemini", "codex"],
        default="all",
        help="Filter by coding agent harness (default: all)",
    )
    ap.add_argument("--transcripts-dir", action="append", help="Custom transcript directory or file (repeatable)")
    ap.add_argument("--skills-dir", action="append", help="Custom installed skills directory (repeatable)")
    ap.add_argument("--no-mcp-list", action="store_true", help="Skip calling `claude mcp list`")
    ap.add_argument("--redact-domains", action="store_true", help="Redact non-localhost domains for public sharing")
    ap.add_argument("--json", action="store_true", help="Print report as JSON to stdout")
    ap.add_argument("--save", metavar="FILE", help="Save JSON snapshot for later `--diff` comparisons")
    ap.add_argument("--diff", metavar="BEFORE_JSON", help="Compare against a saved JSON snapshot")
    ap.add_argument("--html", metavar="HTML_FILE", help="Write a self-contained visual HTML report")
    a = ap.parse_args(argv)

    rep = generate_report(
        days=a.days,
        project=a.project,
        harness=a.harness,
        transcripts_dirs=a.transcripts_dir,
        skills_dirs=a.skills_dir,
        run_mcp_list=not a.no_mcp_list,
        redact_domains=a.redact_domains,
    )

    diff_before = None
    if a.diff:
        with open(os.path.expanduser(a.diff), "r", encoding="utf-8") as fh:
            diff_before = json.load(fh)

    if a.save:
        save_path = os.path.expanduser(a.save)
        parent = os.path.dirname(save_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(save_path, "w", encoding="utf-8") as fh:
            json.dump(rep, fh, indent=2)
            fh.write("\n")

    if a.html:
        html_path = os.path.expanduser(a.html)
        parent = os.path.dirname(html_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(html_path, "w", encoding="utf-8") as fh:
            fh.write(format_html(rep, diff_before=diff_before))

    if a.json:
        print(json.dumps(rep, indent=2))
    else:
        print(format_markdown(rep, diff_before=diff_before))
    return 0


if __name__ == "__main__":
    sys.exit(main())
