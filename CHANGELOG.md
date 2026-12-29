# Changelog

All notable changes to this project will be documented in this file.

## [0.1.0] - 2026-12-28

### Added
- Streaming JSONL/NDJSON parser supporting `.gz` files, stdin (`-`), malformed line tracking, and `--strict` mode.
- `jsonlpeek stats`: nested schema inference, type mixes, missing rates, unique counts, numeric percentiles (min/p50/p95/max), top values, timestamp range detection, and severity/level breakdown.
- `jsonlpeek query`: human-friendly `--where` filters (`=`, `!=`, `>`, `>=`, `<`, `<=`, `~`, `!~`, `exists:`, `missing:`), field projection, sorting, limits, and `table|jsonl|csv|json` output formats.
- `jsonlpeek diff`: schema drift detection, numeric mean/p95 delta summaries, categorical/level distribution shifts, and optional `--key` record-level comparison.
- `jsonlpeek html`: zero-network, single-file self-contained interactive HTML report with inline SVG timeline histogram, severity bars, live search, column sorting, pagination, table/card views, schema tab, JSON inspector drawer, light/dark toggle, and XSS-safe embedding.
- Zero external runtime dependencies; Python 3.9+ standard library only.
- Terminal demo GIF, HTML report screenshot, and a comparison with related tools in the README.
- Installable source distribution and universal wheel attached to the first GitHub Release.
