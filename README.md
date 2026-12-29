# jsonlpeek

[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](LICENSE)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue)](pyproject.toml)
[![Zero dependencies](https://img.shields.io/badge/dependencies-zero-brightgreen)](pyproject.toml)

**Zero-dependency CLI to inspect, query, diff, and export JSONL/NDJSON files to self-contained interactive HTML reports.**

![Terminal demo: summarizing JSONL with stats, filtering errors with query --where, and exporting an HTML report](docs/assets/demo.gif)

Working with structured logs, AI agent transcripts, LLM eval runs, or streaming API exports? `jsonlpeek` turns raw `.jsonl`, `.ndjson`, `.jsonl.gz`, or piped stdin into fast terminal summaries, clean filtered output, side-by-side diffs, or a **single offline HTML file** you can double-click or upload as a CI artifact.

- **Zero dependencies** — pure Python 3.9+ standard library.
- **Offline & private** — generated HTML makes zero network requests (no CDNs, no external fonts, no telemetry).
- **Handles real-world logs** — nested dot-paths, mixed schemas, non-object JSON lines, `.gz` files, stdin (`-`), and malformed line tracking (`--strict` when you want CI to fail).
- **XSS-safe HTML reports** — safe JSON script embedding and DOM-only rendering so untrusted log messages cannot execute scripts.

---

## Why jsonlpeek?

jq, VisiData, lnav, and DuckDB are all capable tools, and each is better than jsonlpeek at some jobs. jsonlpeek is a small, focused option for getting from a JSONL file to a summary, a comparison, or a report you can hand to someone else.

Use **jsonlpeek** when you want to:

- **Run without installing packages.** If Python 3.9+ is available, a downloaded copy runs directly with `PYTHONPATH=src python3 -m jsonlpeek`. There are no third-party dependencies.
- **Share one offline HTML file.** Send a self-contained, interactive report that the recipient can open by double-clicking, with no server or internet connection needed.
- **Diff two runs.** Compare schema changes, category counts, and numeric shifts in one command, and use `--key` to see which individual records changed.
- **Inspect AI agent or LLM eval logs.** Check failed outcomes, token counts, scores, and latency, then compare a baseline run with a candidate run before and after a prompt or model change.

| Tool | Best at | Choose it instead when… |
| --- | --- | --- |
| [jq](https://jqlang.org/) | A lightweight, dependency-free command-line processor that reads a stream of JSON values and filters, slices, maps, and transforms them with its own language. | You need to reshape JSON, build complex pipelines, or use a single binary that doesn't require Python. |
| [VisiData](https://www.visidata.org/) | An interactive, spreadsheet-like terminal tool for exploring, cleaning, and editing tabular data across many formats. It supports joins, frequency and pivot tables, and HTML export. | You want to explore or edit data interactively, work with formats other than JSONL, or browse millions of rows. VisiData can also export tables to HTML and find rows that differ between sheets. |
| [lnav](https://lnav.org/) | A terminal log viewer that merges files by time, follows new log entries, pretty-prints JSON lines, and queries logs with SQLite. | You need to watch live logs or investigate several log files together in different formats. |
| [DuckDB](https://duckdb.org/docs/current/data/json/overview) | An embedded analytical database that uses SQL to query JSON and NDJSON, automatically infer schemas, and read many files at once. | You need joins, complex aggregations, or analysis of very large datasets, or want to combine JSON with other data formats. |

**Limitations:** jsonlpeek reads files or piped input as a snapshot and does not follow live logs. Its commands collect the parsed records in memory, and HTML reports embed the first 10,000 records by default (`--max-rows` changes this). The other tools can also be used alongside it: `jsonlpeek query ... --format jsonl` pipes cleanly into jq or another jsonlpeek command.

## HTML report

![Offline HTML report generated from examples/app-logs.jsonl, showing summary cards, a timeline, severity breakdown, and searchable records](docs/assets/html-report.png)

---

## Install

Requires Python 3.9+ and no additional runtime packages. jsonlpeek is not on PyPI yet; install the released version directly from GitHub.

**From Git** (requires Git):

```sh
pip install git+https://github.com/hectorsilvarod/jsonlpeek@v0.1.0
```

**From the release wheel** (no Git required):

```sh
pip install https://github.com/hectorsilvarod/jsonlpeek/releases/download/v0.1.0/jsonlpeek-0.1.0-py3-none-any.whl
```

You can also download the `.whl` file from the [v0.1.0 release](https://github.com/hectorsilvarod/jsonlpeek/releases/tag/v0.1.0) and run `pip install ./jsonlpeek-0.1.0-py3-none-any.whl`. A virtual environment is recommended for pip installs.

**Without installing anything**, download or clone the repository and run it from the project folder:

```sh
PYTHONPATH=src python3 -m jsonlpeek --help
```

On Windows PowerShell, set the variable first: `$env:PYTHONPATH = "src"; python -m jsonlpeek --help`.

For local development from a clone, use `pip install -e .`.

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
