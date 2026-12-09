import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USAGE_SCRIPT = ROOT / "skills" / "leanroot" / "scripts" / "usage_report.py"
CAP_SHOT_SCRIPT = ROOT / "skills" / "leanroot" / "hooks" / "cap-screenshot.py"
CAP_TREE_SCRIPT = ROOT / "skills" / "leanroot" / "hooks" / "cap-read-page.py"


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


usage_report = _load_module("usage_report", USAGE_SCRIPT)
cap_screenshot = _load_module("cap_screenshot", CAP_SHOT_SCRIPT)
cap_read_page = _load_module("cap_read_page", CAP_TREE_SCRIPT)


class TestHooks(unittest.TestCase):
    def test_cap_screenshot_single_and_zoom(self):
        ev = {
            "tool_name": "mcp__claude-in-chrome__computer",
            "tool_input": {"action": "screenshot", "tabId": 7},
        }
        out = cap_screenshot.transform_event(ev, cap=0.5)
        self.assertIsNotNone(out)
        updated = out["hookSpecificOutput"]["updatedInput"]
        self.assertEqual(updated["scale"], 0.5)
        self.assertEqual(updated["tabId"], 7)

        # Already small scale is untouched
        ev_small = {
            "tool_name": "mcp__claude-in-chrome__computer",
            "tool_input": {"action": "screenshot", "scale": 0.4, "tabId": 7},
        }
        self.assertIsNone(cap_screenshot.transform_event(ev_small, cap=0.5))

        # Zoom action is never downscaled
        ev_zoom = {
            "tool_name": "mcp__claude-in-chrome__computer",
            "tool_input": {"action": "zoom", "region": [0, 0, 200, 200]},
        }
        self.assertIsNone(cap_screenshot.transform_event(ev_zoom, cap=0.5))

    def test_cap_screenshot_browser_batch_and_cli(self):
        ev = {
            "tool_name": "mcp__claude-in-chrome__browser_batch",
            "tool_input": {
                "tabId": 3,
                "actions": [
                    {"name": "computer", "input": {"action": "left_click", "coordinate": [10, 20]}},
                    {"name": "mcp__claude-in-chrome__computer", "input": {"action": "screenshot", "scale": 1.0}},
                ],
            },
        }
        proc = subprocess.run(
            [sys.executable, str(CAP_SHOT_SCRIPT)],
            input=json.dumps(ev),
            text=True,
            capture_output=True,
            check=True,
        )
        parsed = json.loads(proc.stdout)
        acts = parsed["hookSpecificOutput"]["updatedInput"]["actions"]
        self.assertNotIn("scale", acts[0]["input"])
        self.assertEqual(acts[1]["input"]["scale"], 0.5)

        # Malformed JSON must fail open silently (exit 0, empty stdout)
        bad = subprocess.run(
            [sys.executable, str(CAP_SHOT_SCRIPT)],
            input="{not-json",
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertEqual(bad.stdout.strip(), "")

    def test_cap_read_page_depth(self):
        ev = {"tool_name": "mcp__claude-in-chrome__read_page", "tool_input": {"tabId": 1}}
        out = cap_read_page.transform_event(ev, max_depth=5)
        self.assertEqual(out["hookSpecificOutput"]["updatedInput"]["depth"], 5)
        self.assertEqual(out["hookSpecificOutput"]["updatedInput"]["tabId"], 1)

        # Targeted ref_id read is left uncapped
        targeted = {"tool_name": "mcp__claude-in-chrome__read_page", "tool_input": {"tabId": 1, "ref_id": "ref_12"}}
        self.assertIsNone(cap_read_page.transform_event(targeted, max_depth=5))

        # Depth already <= limit is untouched
        shallow = {"tool_name": "mcp__claude-in-chrome__read_page", "tool_input": {"tabId": 1, "depth": 3}}
        self.assertIsNone(cap_read_page.transform_event(shallow, max_depth=5))


class TestUsageReport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.logs = self.base / "logs"
        self.skills = self.base / "skills"
        self.logs.mkdir()
        self.skills.mkdir()

        # Create 3 installed skills: 1 used, 1 unused always-on, 1 hidden by Taproot
        for name, desc, extra in [
            ("leanroot", "Cut token, latency, and context waste in coding agents.", ""),
            ("unused-heavy-skill", "Unused skill sitting in the always-on list every turn.", ""),
            ("hidden-skill", "Routed behind Taproot.", "disable-model-invocation: true # taproot\n"),
        ]:
            d = self.skills / name
            d.mkdir()
            (d / "SKILL.md").write_text(
                f"---\nname: {name}\ndescription: {desc}\n{extra}---\n# {name}\n",
                encoding="utf-8",
            )

        # 1. Claude Code JSONL fixture
        claude_lines = [
            {
                "message": {
                    "usage": {
                        "input_tokens": 2000,
                        "cache_read_input_tokens": 18000,
                        "cache_creation_input_tokens": 1000,
                        "output_tokens": 450,
                    },
                    "content": [
                        {"type": "tool_use", "id": "t1", "name": "Skill", "input": {"skill": "leanroot"}},
                        {
                            "type": "tool_use",
                            "id": "t2",
                            "name": "mcp__claude-in-chrome__navigate",
                            "input": {"url": "http://localhost:3000/dashboard"},
                        },
                        {
                            "type": "tool_use",
                            "id": "t3",
                            "name": "mcp__claude-in-chrome__computer",
                            "input": {"action": "screenshot"},
                        },
                        {
                            "type": "tool_use",
                            "id": "t4",
                            "name": "mcp__github__list_issues",
                            "input": {"repo": "demo"},
                        },
                    ],
                }
            },
            {
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": "t3",
                            "content": [
                                {"type": "image", "source": {"type": "base64", "data": "AAAA"}},
                                {"type": "text", "text": "x" * 4096},
                            ],
                        }
                    ]
                }
            },
        ]
        (self.logs / "claude-session.jsonl").write_text(
            "\n".join(json.dumps(x) for x in claude_lines) + "\n",
            encoding="utf-8",
        )

        # 2. Antigravity transcript.jsonl fixture
        agy_lines = [
            {
                "step_index": 1,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "input_tokens": 3000,
                "cache_read_tokens": 12000,
                "output_tokens": 300,
                "tool_calls": [
                    {
                        "name": "call_mcp_tool",
                        "args": {
                            "ServerName": '"postgres"',
                            "ToolName": '"postgres_query"',
                            "Arguments": '{"query":"SELECT 1"}',
                        },
                    },
                    {
                        "name": "invoke_subagent",
                        "args": {"TypeName": '"research"', "Role": '"Scout"'},
                    },
                ],
            }
        ]
        (self.logs / "agy-transcript.jsonl").write_text(
            "\n".join(json.dumps(x) for x in agy_lines) + "\n",
            encoding="utf-8",
        )

        # 3. Codex JSONL fixture
        codex_lines = [
            {
                "type": "event_msg",
                "payload": {
                    "type": "token_count",
                    "info": {"last_token_usage": {"input_tokens": 1000, "cached_input_tokens": 4000, "output_tokens": 200}},
                },
            },
            {
                "type": "response_item",
                "payload": {
                    "type": "function_call",
                    "name": "mcp__playwright__browser_navigate",
                    "arguments": json.dumps({"url": "https://admin.internal.example/users"}),
                },
            },
        ]
        (self.logs / "codex-rollout.jsonl").write_text(
            "\n".join(json.dumps(x) for x in codex_lines) + "\n",
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_multi_harness_report_and_redaction(self):
        rep = usage_report.generate_report(
            days=30,
            transcripts_dirs=[str(self.logs)],
            skills_dirs=[str(self.skills)],
            run_mcp_list=False,
            redact_domains=True,
        )
        self.assertEqual(rep["sessions_total"], 3)
        self.assertEqual(rep["sessions_by_harness"]["claude"], 1)
        self.assertEqual(rep["sessions_by_harness"]["antigravity"], 1)
        self.assertEqual(rep["sessions_by_harness"]["codex"], 1)

        self.assertEqual(rep["mcp_calls"]["claude-in-chrome"], 2)
        self.assertEqual(rep["mcp_calls"]["github"], 1)
        self.assertEqual(rep["mcp_calls"]["postgres"], 1)
        self.assertEqual(rep["mcp_calls"]["playwright"], 1)
        self.assertEqual(rep["screenshots_total"], 1)
        self.assertEqual(rep["browser_text_kb_total"], 4)
        self.assertEqual(rep["skills_used"]["leanroot"], 1)
        self.assertEqual(rep["subagents"]["research"], 1)

        # Redaction preserves localhost while masking external domain
        self.assertIn("localhost:3000", rep["sites"])
        self.assertNotIn("admin.internal.example", rep["sites"])
        self.assertIn("site-1.redacted", rep["sites"])

        # Skills audit counts active vs hidden vs unused
        sk = rep["skills_audit"]
        self.assertEqual(sk["total_installed"], 3)
        self.assertEqual(sk["active_listed_count"], 2)
        self.assertEqual(sk["unused_listed_count"], 1)
        self.assertIn("unused-heavy-skill", sk["unused_sample"])

    def test_mcp_list_parser(self):
        sample = "\n".join([
            "Checking MCP server health...",
            "github: gh mcp - ✔ Connected",
            "claude.ai Notion: https://mcp.notion.com - ✔ Connected",
            "broken-local: node missing.js - ✘ Failed to connect",
            "idle-postgres: npx pg-mcp - ✔ Connected",
        ])
        parsed = usage_report.parse_mcp_list_output(sample, ["github", "claude_ai_Notion"])
        self.assertEqual(parsed["broken"], ["broken-local"])
        self.assertEqual(parsed["idle"], ["broken-local", "idle-postgres"])

    def test_cli_save_diff_and_html(self):
        before_path = self.base / "before.json"
        html_path = self.base / "report.html"

        # Save baseline with artificially higher screenshot count
        baseline = usage_report.generate_report(
            days=30,
            transcripts_dirs=[str(self.logs)],
            skills_dirs=[str(self.skills)],
            run_mcp_list=False,
        )
        baseline["screenshots_total"] = 45
        before_path.write_text(json.dumps(baseline), encoding="utf-8")

        proc = subprocess.run(
            [
                sys.executable,
                str(USAGE_SCRIPT),
                "--days", "30",
                "--transcripts-dir", str(self.logs),
                "--skills-dir", str(self.skills),
                "--no-mcp-list",
                "--diff", str(before_path),
                "--html", str(html_path),
            ],
            text=True,
            capture_output=True,
            check=True,
        )
        self.assertIn("## Before vs after", proc.stdout)
        self.assertIn("| Screenshots captured | 45 | 1 | -44 |", proc.stdout)
        self.assertTrue(html_path.is_file())
        html_text = html_path.read_text(encoding="utf-8")
        self.assertIn("Leanroot Usage Report", html_text)
        self.assertIn("Before vs After Cleanup", html_text)


if __name__ == "__main__":
    unittest.main()
