from __future__ import annotations

import unittest

from jsonlpeek.diff import diff_jsonl, format_diff_text
from jsonlpeek.parser import load_jsonl_text


class TestDiff(unittest.TestCase):
    def test_schema_numeric_and_keyed_diff(self) -> None:
        base = load_jsonl_text(
            '\n'.join([
                '{"id":"t1","outcome":"fail","latency_ms":1000,"score":0}',
                '{"id":"t2","outcome":"pass","latency_ms":500,"score":1}',
                '{"id":"t3","outcome":"pass","latency_ms":600,"old_flag":true}',
            ]),
            source="base.jsonl",
        )
        target = load_jsonl_text(
            '\n'.join([
                '{"id":"t1","outcome":"pass","latency_ms":700,"score":1.0,"cache_hit":true}',
                '{"id":"t2","outcome":"pass","latency_ms":400,"score":1,"cache_hit":true}',
                '{"id":"t4","outcome":"pass","latency_ms":300,"score":1,"cache_hit":false}',
            ]),
            source="target.jsonl",
        )
        result = diff_jsonl(base, target, key_field="id")
        self.assertEqual(result["records"]["delta"], 0)
        self.assertEqual(result["schema"]["added"], ["cache_hit"])
        self.assertEqual(result["schema"]["removed"], ["old_flag"])

        kd = result["keyed_diff"]
        self.assertEqual(kd["added_count"], 1)
        self.assertEqual(kd["removed_count"], 1)
        self.assertEqual(kd["changed_count"], 2)
        self.assertEqual(kd["added_keys"], ["t4"])
        self.assertEqual(kd["removed_keys"], ["t3"])

        text = format_diff_text(result)
        self.assertIn("+ cache_hit", text)
        self.assertIn("- old_flag", text)
        self.assertIn("Numeric deltas", text)
        self.assertIn("Record diff (key=id):", text)


if __name__ == "__main__":
    unittest.main()
