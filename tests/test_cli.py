from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from jsonlpeek.cli import main

ROOT = Path(__file__).resolve().parent.parent
APP_LOGS = str(ROOT / "examples" / "app-logs.jsonl")
EVAL_BASE = str(ROOT / "examples" / "eval-baseline.jsonl")
EVAL_CAND = str(ROOT / "examples" / "eval-candidate.jsonl")


class TestCli(unittest.TestCase):
    def test_stats_json_output(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["stats", APP_LOGS, "--json"])
        self.assertEqual(code, 0)
        data = json.loads(buf.getvalue())
        self.assertEqual(data["total_records"], 12)
        self.assertEqual(data["level_field"], "level")

    def test_query_command(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["query", APP_LOGS, "--where", "status_code>=500", "--sort", "-latency_ms", "--format", "jsonl"])
        self.assertEqual(code, 0)
        rows = [json.loads(line) for line in buf.getvalue().splitlines() if line.strip()]
        self.assertEqual(len(rows), 4)
        self.assertGreaterEqual(rows[0]["latency_ms"], rows[-1]["latency_ms"])

    def test_diff_command(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = main(["diff", EVAL_BASE, EVAL_CAND, "--key", "id", "--json"])
        self.assertEqual(code, 0)
        diff = json.loads(buf.getvalue())
        self.assertEqual(diff["keyed_diff"]["added_count"], 1)
        self.assertIn("cache_hit", diff["schema"]["added"])

    def test_html_command_writes_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "report.html"
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = main(["html", APP_LOGS, "-o", str(out), "--title", "Demo Logs"])
            self.assertEqual(code, 0)
            self.assertTrue(out.exists())
            content = out.read_text(encoding="utf-8")
            self.assertIn("Demo Logs", content)
            self.assertIn("jsonlpeek-data", content)

    def test_missing_file_returns_nonzero(self) -> None:
        err = io.StringIO()
        with redirect_stderr(err):
            code = main(["stats", "/nonexistent/path/nope.jsonl"])
        self.assertEqual(code, 1)
        self.assertIn("not found", err.getvalue().lower())


if __name__ == "__main__":
    unittest.main()
