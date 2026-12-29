from __future__ import annotations

import json
import unittest

from jsonlpeek.parser import load_jsonl_text
from jsonlpeek.query import filter_and_sort, format_query_output, parse_predicate


SAMPLE = "\n".join([
    '{"id":1,"level":"info","status":200,"latency":12.5,"user":{"role":"member"},"msg":"ok"}',
    '{"id":2,"level":"error","status":504,"latency":3001,"user":{"role":"admin"},"error":"timeout","msg":"gateway timeout"}',
    '{"id":3,"level":"warn","status":429,"latency":45,"user":{"role":"member"},"msg":"rate limited"}',
    '{"id":4,"level":"error","status":500,"latency":820,"user":{"role":"admin"},"error":"boom","msg":"crash"}',
])


class TestQuery(unittest.TestCase):
    def test_invalid_predicate_raises(self) -> None:
        with self.assertRaises(ValueError):
            parse_predicate("not a valid filter")

    def test_where_operators(self) -> None:
        recs = load_jsonl_text(SAMPLE).records
        self.assertEqual([r.data["id"] for r in filter_and_sort(recs, where=["status>=500"])], [2, 4])
        self.assertEqual([r.data["id"] for r in filter_and_sort(recs, where=["user.role=admin"])], [2, 4])
        self.assertEqual([r.data["id"] for r in filter_and_sort(recs, where=["level!=info"])], [2, 3, 4])
        self.assertEqual([r.data["id"] for r in filter_and_sort(recs, where=["msg~timeout"])], [2])
        self.assertEqual([r.data["id"] for r in filter_and_sort(recs, where=["error!~timeout"])], [1, 3, 4])
        self.assertEqual([r.data["id"] for r in filter_and_sort(recs, where=["exists:error"])], [2, 4])
        self.assertEqual([r.data["id"] for r in filter_and_sort(recs, where=["missing:error"])], [1, 3])

    def test_grep_sort_and_limit(self) -> None:
        recs = load_jsonl_text(SAMPLE).records
        res = filter_and_sort(recs, grep="admin", sort_by="-latency", limit=1)
        self.assertEqual(len(res), 1)
        self.assertEqual(res[0].data["id"], 2)

    def test_output_formats(self) -> None:
        recs = load_jsonl_text(SAMPLE).records
        subset = filter_and_sort(recs, where=["level=error"], sort_by="id")

        table = format_query_output(subset, fmt="table", fields=["id", "status", "user.role"])
        self.assertIn("user.role", table)
        self.assertIn("504", table)

        csv_out = format_query_output(subset, fmt="csv", fields=["id", "msg"])
        self.assertEqual(csv_out.splitlines()[0], "id,msg")
        self.assertEqual(len(csv_out.splitlines()), 3)

        jsonl_out = format_query_output(subset, fmt="jsonl", fields=["id"])
        self.assertEqual([json.loads(line) for line in jsonl_out.splitlines()], [{"id": 2}, {"id": 4}])

        json_out = format_query_output(subset, fmt="json", fields=["id"])
        self.assertEqual(json.loads(json_out), [{"id": 2}, {"id": 4}])


if __name__ == "__main__":
    unittest.main()
