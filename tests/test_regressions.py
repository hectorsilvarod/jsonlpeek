from __future__ import annotations

import gzip
import io
import os
import json
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from jsonlpeek.cli import main
from jsonlpeek.html_report import render_html_report
from jsonlpeek.parser import load_jsonl, load_jsonl_text, parse_timestamp


class TestRegressions(unittest.TestCase):
    def run_cli(self, args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(args)
        return code, out.getvalue(), err.getvalue()

    def test_utf8_bom(self):
        text = "\ufeff{\"a\": 1}\n{\"a\": 2}\n"
        with tempfile.TemporaryDirectory() as tmp:
            plain = Path(tmp) / "bom.jsonl"
            plain.write_text(text, encoding="utf-8")
            compressed = Path(tmp) / "bom.jsonl.gz"
            compressed.write_bytes(gzip.compress(text.encode("utf-8")))
            with patch("sys.stdin", io.StringIO(text)):
                stdin = load_jsonl("-", strict=True)
            results = [
                load_jsonl(str(plain), strict=True),
                load_jsonl(str(compressed), strict=True),
                load_jsonl_text(text, strict=True),
                stdin,
            ]
        for loaded in results:
            self.assertEqual([r.data for r in loaded.records], [{"a": 1}, {"a": 2}])
            self.assertEqual(loaded.errors, [])

    def test_fractional_timestamps(self):
        for fraction, microsecond in [
            ("1", 100000),
            ("12", 120000),
            ("123", 123000),
            ("12345", 123450),
            ("123456", 123456),
            ("123456789", 123456),
        ]:
            with self.subTest(fraction=fraction):
                dt = parse_timestamp("2026-12-28T18:00:02." + fraction + "Z")
                self.assertIsNotNone(dt)
                assert dt is not None
                self.assertEqual(dt.microsecond, microsecond)

    def test_html_nonfinite_numbers(self):
        loaded = load_jsonl_text('{"a": NaN, "b": [Infinity, -Infinity], "c": "NaN"}\n')
        doc = render_html_report(loaded)
        match = re.search(r'<script id="jsonlpeek-data" type="application/json">(.*?)<\/script>', doc, re.S)
        self.assertIsNotNone(match)
        assert match is not None

        def reject(value):
            raise AssertionError("Invalid JSON constant: " + value)

        payload = json.loads(match.group(1), parse_constant=reject)
        self.assertEqual(
            payload["rows"][0]["raw"],
            {"a": "NaN", "b": ["Infinity", "-Infinity"], "c": "NaN"},
        )

    def test_html_does_not_overwrite_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "input.jsonl"
            p.write_text('{"a": 1}\n', encoding="utf-8")
            link = Path(tmp) / "link.jsonl"
            os.link(p, link)
            outputs = [p] + ([link] if link.exists() else [])
            for output in outputs:
                code, _, err = self.run_cli(["html", str(p), "-o", str(output)])
                self.assertEqual(code, 1)
                self.assertIn("different from the input", err)
                self.assertEqual(p.read_text(encoding="utf-8"), '{"a": 1}\n')

    def test_unreadable_inputs_report_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            corrupt = Path(tmp) / "corrupt.jsonl.gz"
            data = gzip.compress(b'{"a": 1}\n' * 200)
            corrupt.write_bytes(data[: len(data) // 2])
            invalid = Path(tmp) / "invalid.jsonl.gz"
            invalid.write_bytes(b"not gzip")
            for p in [Path(tmp), corrupt, invalid]:
                with self.subTest(path=p.name):
                    code, _, err = self.run_cli(["stats", str(p)])
                    self.assertEqual(code, 1)
                    self.assertTrue(err.startswith("error:"))


if __name__ == "__main__":
    unittest.main()
