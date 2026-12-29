from __future__ import annotations

import unittest

from jsonlpeek.parser import load_jsonl_text
from jsonlpeek.stats import compute_stats, format_stats_text, percentile


class TestStats(unittest.TestCase):
    def test_percentile_interpolation(self) -> None:
        self.assertEqual(percentile([10.0], 95), 10.0)
        self.assertEqual(percentile([10.0, 20.0, 30.0, 40.0], 50), 25.0)
        self.assertAlmostEqual(percentile([0.0, 100.0], 95), 95.0)

    def test_compute_stats_detects_timestamp_level_and_numerics(self) -> None:
        raw = "\n".join([
            '{"timestamp":"2026-12-28T10:00:00Z","level":"info","latency_ms":10,"user":{"role":"member"}}',
            '{"timestamp":"2026-12-28T10:01:00Z","level":"info","latency_ms":20,"user":{"role":"member"}}',
            '{"timestamp":"2026-12-28T10:02:00Z","level":"warn","latency_ms":30,"user":{"role":"admin"}}',
            '{"timestamp":"2026-12-28T10:03:00Z","level":"error","latency_ms":100,"user":{"role":"admin"}}',
            "{broken",
        ])
        summary = compute_stats(load_jsonl_text(raw, source="sample.jsonl"))
        self.assertEqual(summary["total_records"], 4)
        self.assertEqual(summary["parse_errors"], 1)
        self.assertEqual(summary["timestamp_field"], "timestamp")
        self.assertEqual(summary["level_field"], "level")
        self.assertEqual(summary["time_range"]["duration_seconds"], 180.0)
        self.assertTrue(len(summary["timeline"]) >= 1)

        fields = {f["path"]: f for f in summary["fields"]}
        self.assertIn("user.role", fields)
        self.assertEqual(fields["latency_ms"]["numeric"]["min"], 10)
        self.assertEqual(fields["latency_ms"]["numeric"]["max"], 100)
        self.assertEqual(fields["latency_ms"]["numeric"]["mean"], 40)

        rendered = format_stats_text(summary)
        self.assertIn("sample.jsonl", rendered)
        self.assertIn("Breakdown (level):", rendered)
        self.assertIn("Parse error samples:", rendered)

    def test_empty_input(self) -> None:
        summary = compute_stats(load_jsonl_text(""))
        self.assertEqual(summary["total_records"], 0)
        self.assertEqual(summary["field_count"], 0)
        self.assertIsNone(summary["timestamp_field"])
        self.assertIsNone(summary["level_field"])


if __name__ == "__main__":
    unittest.main()
