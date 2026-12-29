"""Command-line interface for jsonlpeek."""

from __future__ import annotations

import argparse
import os
import sys
import zlib
import webbrowser
from pathlib import Path
from typing import Sequence

from . import __version__
from .diff import diff_jsonl, format_diff_json, format_diff_text
from .html_report import render_html_report
from .parser import load_jsonl
from .query import filter_and_sort, format_query_output
from .stats import compute_stats, format_stats_json, format_stats_text


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="jsonlpeek",
        description="Inspect, query, diff, and export JSONL/NDJSON files to self-contained interactive HTML reports.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"jsonlpeek {__version__}",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # stats
    p_stats = sub.add_parser("stats", help="Summarize schema, types, percentiles, timestamps, and breakdown.")
    p_stats.add_argument("input", help="Path to JSONL/NDJSON/.gz file, or '-' for stdin.")
    p_stats.add_argument("--json", action="store_true", help="Output summary as JSON.")
    p_stats.add_argument("--max-depth", type=int, default=4, help="Max nesting depth to flatten (default: 4).")
    p_stats.add_argument("--top", type=int, default=5, help="Top values to keep per field (default: 5).")
    p_stats.add_argument("--max-rows", type=int, default=None, help="Stop reading after N valid records.")
    p_stats.add_argument("--strict", action="store_true", help="Fail immediately on malformed JSON lines.")

    # query
    p_query = sub.add_parser("query", help="Filter, search, sort, and project records without jq boilerplate.")
    p_query.add_argument("input", help="Path to JSONL/NDJSON/.gz file, or '-' for stdin.")
    p_query.add_argument(
        "-w", "--where",
        action="append",
        default=[],
        help="Filter expression: field=val, !=, >, >=, <, <=, ~regex, !~regex, exists:field, missing:field.",
    )
    p_query.add_argument("-g", "--grep", default=None, help="Case-insensitive regex search across each record.")
    p_query.add_argument("-f", "--fields", default=None, help="Comma-separated fields (supports dot-paths).")
    p_query.add_argument("-s", "--sort", dest="sort_by", default=None, help="Sort field (prefix with '-' for descending).")
    p_query.add_argument("-n", "--limit", type=int, default=None, help="Limit number of output records.")
    p_query.add_argument(
        "--format",
        choices=("table", "jsonl", "json", "csv"),
        default="table",
        help="Output format (default: table).",
    )
    p_query.add_argument("--strict", action="store_true", help="Fail immediately on malformed JSON lines.")

    # diff
    p_diff = sub.add_parser("diff", help="Compare two JSONL files for schema drift, metric shifts, and keyed changes.")
    p_diff.add_argument("base", help="Baseline JSONL/NDJSON/.gz file.")
    p_diff.add_argument("target", help="Target JSONL/NDJSON/.gz file.")
    p_diff.add_argument("-k", "--key", default=None, help="Field path to match records across files (e.g. id).")
    p_diff.add_argument("--max-examples", type=int, default=20, help="Max keyed diff examples to display.")
    p_diff.add_argument("--json", action="store_true", help="Output diff as JSON.")
    p_diff.add_argument("--strict", action="store_true", help="Fail immediately on malformed JSON lines.")

    # html
    p_html = sub.add_parser("html", help="Generate a single-file, zero-network interactive HTML explorer.")
    p_html.add_argument("input", help="Path to JSONL/NDJSON/.gz file, or '-' for stdin.")
    p_html.add_argument("-o", "--output", default=None, help="Output HTML file path (default: <input>.report.html).")
    p_html.add_argument("--title", default=None, help="Custom report title.")
    p_html.add_argument("--max-rows", type=int, default=10_000, help="Max records to embed (default: 10000).")
    p_html.add_argument("--max-depth", type=int, default=4, help="Max nesting depth to flatten (default: 4).")
    p_html.add_argument("--open", action="store_true", help="Open generated report in the default browser.")
    p_html.add_argument("--strict", action="store_true", help="Fail immediately on malformed JSON lines.")

    return parser


def _default_html_path(source: str) -> Path:
    if source == "-":
        return Path("jsonlpeek.report.html")
    p = Path(source)
    name = p.name
    for suffix in (".gz", ".gzip", ".jsonl", ".ndjson"):
        if name.lower().endswith(suffix):
            name = name[: -len(suffix)]
    return Path(f"{name}.report.html")


def _normalize_sort_arg(argv: Sequence[str]) -> list[str]:
    """Allow `--sort -field` without argparse treating `-field` as a flag."""
    args = list(argv)
    out: list[str] = []
    i = 0
    while i < len(args):
        tok = args[i]
        if tok in {"-s", "--sort"} and i + 1 < len(args):
            nxt = args[i + 1]
            if nxt.startswith("-") and not nxt.startswith("--") and nxt != "-":
                out.append(f"--sort={nxt}")
                i += 2
                continue
        out.append(tok)
        i += 1
    return out


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    raw_argv = sys.argv[1:] if argv is None else argv
    args = parser.parse_args(_normalize_sort_arg(raw_argv))

    try:
        if args.command == "stats":
            loaded = load_jsonl(args.input, strict=args.strict, max_records=args.max_rows)
            summary = compute_stats(loaded, max_depth=args.max_depth, top_n=args.top)
            output = format_stats_json(summary) if args.json else format_stats_text(summary)
            print(output)
            return 0

        if args.command == "query":
            loaded = load_jsonl(args.input, strict=args.strict)
            matched = filter_and_sort(
                loaded.records,
                where=args.where,
                grep=args.grep,
                sort_by=args.sort_by,
                limit=args.limit,
            )
            fields = [f.strip() for f in args.fields.split(",") if f.strip()] if args.fields else None
            print(format_query_output(matched, fmt=args.format, fields=fields))
            return 0

        if args.command == "diff":
            base = load_jsonl(args.base, strict=args.strict)
            target = load_jsonl(args.target, strict=args.strict)
            result = diff_jsonl(base, target, key_field=args.key, max_examples=args.max_examples)
            output = format_diff_json(result) if args.json else format_diff_text(result)
            print(output)
            return 0

        if args.command == "html":
            loaded = load_jsonl(args.input, strict=args.strict, max_records=args.max_rows)
            html_text = render_html_report(loaded, title=args.title, max_depth=args.max_depth)
            out_path = Path(args.output) if args.output else _default_html_path(args.input)
            if args.input != "-":
                in_path = Path(args.input)
                same = out_path.resolve() == in_path.resolve()
                if not same and out_path.exists() and in_path.exists():
                    same = os.path.samefile(out_path, in_path)
                if same:
                    raise ValueError("Output file must be different from the input file.")
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(html_text, encoding="utf-8")
            print(
                f"Wrote {out_path} ({len(loaded.records):,} records"
                + (f", {len(loaded.errors)} parse errors" if loaded.errors else "")
                + (", truncated" if loaded.truncated else "")
                + ")"
            )
            if args.open:
                webbrowser.open(out_path.resolve().as_uri())
            return 0

    except (OSError, EOFError, ValueError, zlib.error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
