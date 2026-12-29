# jsonlpeek

**Zero-dependency CLI to inspect, query, diff, and export JSONL/NDJSON files to self-contained interactive HTML reports.**

Working with structured logs, AI agent transcripts, LLM eval runs, or streaming API exports? `jsonlpeek` turns raw `.jsonl`, `.ndjson`, `.jsonl.gz`, or piped stdin into fast terminal summaries, clean filtered output, side-by-side diffs, or a **single offline HTML file** you can double-click or upload as a CI artifact.

- **Zero dependencies** — pure Python 3.9+ standard library.
- **Offline & private** — generated HTML makes zero network requests (no CDNs, no external fonts, no telemetry).
- **Handles real-world logs** — nested dot-paths, mixed schemas, non-object JSON lines, `.gz` files, stdin (`-`), and malformed line tracking (`--strict` when you want CI to fail).
- **XSS-safe HTML reports** — safe JSON script embedding and DOM-only rendering so untrusted log messages cannot execute scripts.

---

## Install

Requires Python 3.9+.

```sh
pip install -e .
```

Or run straight from a clone with no install at all:

```sh
PYTHONPATH=src python3 -m jsonlpeek --help
```

---

## Quickstart

### 1. Summarize schema, percentiles, timestamps, and breakdown (`stats`)

```sh
jsonlpeek stats examples/app-logs.jsonl
```

```text
Source:       examples/app-logs.jsonl
Records:      12
Schema:       11 fields
Time range:   2026-12-28T18:00:02+00:00  →  2026-12-28T18:07:05+00:00 (423.0s, field: timestamp)
Breakdown (level): info=6  error=3  warn=2  debug=1

FIELD         TYPES             SEEN    UNIQ  DETAILS
-----------------------------------------------------
latency_ms    float             100%      12  min=2.3 p50=76.55 p95=2533.6 max=3002.5
level         str               100%       4  top: info (6), error (3), warn (2)
method        str               100%       3  top: POST (6), GET (4), JOB (2)
...
```

Add `--json` for machine-readable output.

### 2. Filter & sort without `jq` boilerplate (`query`)

```sh
jsonlpeek query examples/app-logs.jsonl \
  --where "status_code>=500" \
  --sort -latency_ms \
  --fields timestamp,service,status_code,latency_ms,error \
  --format table
```

Supported `--where` operators: `=`, `!=`, `>`, `>=`, `<`, `<=`, `~` (regex), `!~` (negated regex), `exists:field`, `missing:field`.  
Supported `--format` values: `table` (default), `jsonl`, `json`, `csv`.

Also works with pipes and gzipped files:

```sh
cat examples/app-logs.jsonl | jsonlpeek query - --where "user.role=admin" --grep timeout --format jsonl
gzip -c examples/app-logs.jsonl > app-logs.jsonl.gz
jsonlpeek stats app-logs.jsonl.gz
rm app-logs.jsonl.gz
```

### 3. Compare two runs or snapshots (`diff`)

Great for comparing LLM/agent eval runs, before/after deployments, or pipeline outputs:

```sh
jsonlpeek diff examples/eval-baseline.jsonl examples/eval-candidate.jsonl --key id
```

Reports:
- Record & parse error deltas
- Added, removed, and type-changed fields (schema drift)
- Categorical / level / outcome breakdown deltas
- Numeric **mean** and **p95** shifts with percentages
- Optional `--key` record-level added, removed, and modified field diffs

### 4. Generate a single-file interactive HTML explorer (`html`)

```sh
jsonlpeek html examples/app-logs.jsonl -o app-logs.report.html --open
```

The generated HTML file is completely self-contained and includes:
- Summary KPI cards (records, fields, parse errors, time span, error count/rate)
- Clickable **inline SVG timeline histogram** (auto-bucketed from timestamps)
- Clickable **severity/status breakdown bars**
- Live full-text search & `field<op>value` query bar (`/` shortcut)
- Table view and card view with sortable columns and column picker
- **Schema tab** with type badges, coverage bars, percentiles, and clickable top values
- **Parse Errors tab** when malformed JSON lines are present
- Slide-over **JSON inspector drawer** with syntax highlighting, flattened click-to-filter fields, Copy JSON, and `j`/`k` navigation
- Export filtered records back to `.jsonl`
- Light / dark theme toggle

---

## Use in GitHub Actions

Upload an interactive HTML debug report whenever a job writes structured JSONL logs:

```yaml
- name: Build interactive log report
  if: always()
  run: jsonlpeek html logs/run.jsonl -o run-report.html --title "CI Run ${{ github.run_id }}"

- uses: actions/upload-artifact@v4
  if: always()
  with:
    name: jsonl-report
    path: run-report.html
```

---

## Development

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines and [instructions for enabling continuous integration](CONTRIBUTING.md#enabling-continuous-integration).

## License

[MIT](LICENSE)
