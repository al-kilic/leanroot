# Contributing

Thanks for helping improve Leanroot.

## Design Rules

1. **Python 3.9+ standard library only.** Do not add `pip`, `uv`, or third-party runtime packages. Users should be able to run `usage_report.py` and the hooks immediately on any machine with Python 3 installed.
2. **100% local and privacy-preserving.** Never add network calls, telemetry, or external assets (including CDN fonts or scripts in `--html` reports). Snapshots saved via `--save` must record aggregate counts only, never raw user prompts or file contents.
3. **Fail open in hooks.** `PreToolUse` hooks run in the hot path of interactive agent turns: handle malformed input or unexpected tool schemas without crashing or blocking the user's session.

## Running Tests

```bash
git clone https://github.com/al-kilic/leanroot.git
cd leanroot
python3 -m unittest discover -s tests -v
```

## Pull Requests

- Open an issue first for major report format changes or new hooks.
- Add fixture-based unit tests in `tests/test_leanroot.py` for new transcript schemas or hook edge cases.
- Update `README.md`, `skills/leanroot/SKILL.md`, and `CHANGELOG.md` when CLI flags or behavior change.
