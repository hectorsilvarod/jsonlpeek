from __future__ import annotations

import json
import re
import unittest

from jsonlpeek.html_report import render_html_report, safe_json_for_script
from jsonlpeek.parser import load_jsonl_text


class TestHtmlReport(unittest.TestCase):
    def test_safe_json_escapes_script_breakers(self) -> None:
        encoded = safe_json_for_script({"msg": "</script><script>alert(1)</script>&\u2028"})
        self.assertNotIn("</script>", encoded)
        self.assertNotIn("<script>", encoded)
        self.assertNotIn("\u2028", encoded)
        self.assertEqual(json.loads(encoded)["msg"], "</script><script>alert(1)</script>&\u2028")

    def test_report_is_self_contained_and_xss_safe(self) -> None:
        raw = "\n".join([
            '{"timestamp":"2026-12-28T10:00:00Z","level":"error","msg":"</script><img src=x onerror=alert(1)>"}',
            '{"timestamp":"2026-12-28T10:05:00Z","level":"info","msg":"all good"}',
            "{corrupt line",
        ])
        doc = render_html_report(load_jsonl_text(raw, source="xss.jsonl"), title="<Unsafe> & Title")
        self.assertIn("<!DOCTYPE html>", doc)
        self.assertIn("&lt;Unsafe&gt; &amp; Title", doc)
        self.assertNotIn("<img src=x onerror=alert(1)>", doc)
        stripped = doc.replace("http://www.w3.org/2000/svg", "")
        self.assertNotIn("http://", stripped)
        self.assertNotIn("https://", stripped)

        # Embedded payload must be valid JSON inside script tag
        match = re.search(
            r'<script id="jsonlpeek-data" type="application/json">(.*?)</script>',
            doc,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        assert match is not None
        payload = json.loads(match.group(1))
        self.assertEqual(len(payload["rows"]), 2)
        self.assertEqual(len(payload["errors"]), 1)
        self.assertEqual(payload["rows"][0]["raw"]["msg"], "</script><img src=x onerror=alert(1)>")

    def test_no_external_urls_anywhere_in_html(self) -> None:
        doc = render_html_report(load_jsonl_text('{"a": 1}\n', source="a.jsonl"))
        # Only SVG namespace URI is allowed
        stripped = doc.replace("http://www.w3.org/2000/svg", "")
        self.assertNotIn("http://", stripped)
        self.assertNotIn("https://", stripped)


if __name__ == "__main__":
    unittest.main()
