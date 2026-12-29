from __future__ import annotations

import gzip
import tempfile
import unittest
from pathlib import Path

from jsonlpeek.parser import (
    MISSING,
    flatten_record,
    get_path,
    load_jsonl,
    load_jsonl_text,
    parse_timestamp,
)


class TestParser(unittest.TestCase):
    def test_load_jsonl_text_handles_blanks_and_errors(self) -> None:
        raw = '{"a": 1}\n\n{bad json}\n[1, 2, 3]\n"hello"\n'
        loaded = load_jsonl_text(raw)
        self.assertEqual(len(loaded.records), 3)
        self.assertEqual(len(loaded.errors), 1)
        self.assertEqual(loaded.errors[0].line_number, 3)

    def test_strict_mode_raises(self) -> None:
        with self.assertRaises(ValueError):
            load_jsonl_text('{"ok": true}\nnot-json\n', strict=True)

    def test_gzip_transparent_read(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gz_path = Path(tmp) / "logs.jsonl.gz"
            with gzip.open(gz_path, "wt", encoding="utf-8") as fh:
                fh.write('{"id": 1, "msg": "hi"}\n{"id": 2, "msg": "bye"}\n')
            loaded = load_jsonl(str(gz_path))
            self.assertEqual(len(loaded.records), 2)
            self.assertEqual(loaded.records[1].data["msg"], "bye")

    def test_gzip_magic_bytes_without_extension(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            gz_path = Path(tmp) / "logs.dat"
            with gzip.open(gz_path, "wt", encoding="utf-8") as fh:
                fh.write('{"ok": 1}\n')
            loaded = load_jsonl(str(gz_path))
            self.assertEqual(len(loaded.records), 1)

    def test_max_records_truncates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "many.jsonl"
            p.write_text("\n".join(f'{{"i": {i}}}' for i in range(10)) + "\n", encoding="utf-8")
            loaded = load_jsonl(str(p), max_records=4)
            self.assertEqual(len(loaded.records), 4)
            self.assertTrue(loaded.truncated)

    def test_get_path_nested_and_literal(self) -> None:
        obj = {"user": {"id": "u1"}, "tags": ["a", "b"], "a.b": 99}
        self.assertEqual(get_path(obj, "user.id"), "u1")
        self.assertEqual(get_path(obj, "tags.1"), "b")
        self.assertEqual(get_path(obj, "a.b"), 99)
        self.assertIs(get_path(obj, "user.missing"), MISSING)
        self.assertIs(get_path(obj, "tags.9"), MISSING)

    def test_flatten_record(self) -> None:
        flat = flatten_record({"a": {"b": {"c": 1}}, "arr": [1, 2], "x": None}, max_depth=3)
        self.assertEqual(flat, {"a.b.c": 1, "arr": [1, 2], "x": None})
        self.assertEqual(flatten_record("scalar"), {"$": "scalar"})

    def test_parse_timestamp_variants(self) -> None:
        dt_iso = parse_timestamp("2026-12-28T18:00:00Z")
        self.assertIsNotNone(dt_iso)
        assert dt_iso is not None
        self.assertEqual(dt_iso.year, 2026)

        dt_sec = parse_timestamp(1_700_000_000)
        self.assertIsNotNone(dt_sec)
        dt_ms = parse_timestamp(1_700_000_000_000)
        self.assertEqual(dt_sec, dt_ms)

        self.assertIsNone(parse_timestamp("hello"))
        self.assertIsNone(parse_timestamp(42))
        self.assertIsNone(parse_timestamp(True))


if __name__ == "__main__":
    unittest.main()
