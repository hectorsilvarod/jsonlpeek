"""Self-contained, zero-network interactive HTML report generator for JSONL."""

from __future__ import annotations

import html
import json
import math
from datetime import datetime, timezone
from typing import Any

from . import __version__
from .parser import LoadResult, flatten_record
from .stats import compute_stats


def safe_json_for_script(obj: Any) -> str:
    """Serialize JSON safely for embedding inside a <script type='application/json'> tag."""
    def sanitize(value: Any) -> Any:
        # Browser JSON.parse rejects NaN and Infinity, which Python accepts.
        if isinstance(value, float) and not math.isfinite(value):
            return "NaN" if math.isnan(value) else ("Infinity" if value > 0 else "-Infinity")
        if isinstance(value, dict):
            return {k: sanitize(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [sanitize(v) for v in value]
        return value

    raw = json.dumps(sanitize(obj), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return (
        raw.replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _select_default_columns(summary: dict[str, Any], max_cols: int = 7) -> list[str]:
    fields = [f["path"] for f in summary.get("fields", [])]
    selected: list[str] = []
    for preferred in (
        summary.get("timestamp_field"),
        summary.get("level_field"),
        "service",
        "method",
        "path",
        "endpoint",
        "status_code",
        "latency_ms",
        "duration_ms",
        "message",
        "msg",
        "error",
        "id",
    ):
        if preferred and preferred in fields and preferred not in selected:
            selected.append(preferred)
        if len(selected) >= max_cols:
            break
    for f in fields:
        if f not in selected:
            selected.append(f)
        if len(selected) >= max_cols:
            break
    return selected


def build_report_payload(
    loaded: LoadResult,
    *,
    title: str | None = None,
    max_depth: int = 4,
    summary: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the JSON payload embedded inside the HTML viewer."""
    report_summary = summary if summary is not None else compute_stats(loaded, max_depth=max_depth)
    rows: list[dict[str, Any]] = []
    for rec in loaded.records:
        flat = flatten_record(rec.data, max_depth=max_depth)
        rows.append(
            {
                "line": rec.line_number,
                "raw": rec.data,
                "flat": flat,
            }
        )

    return {
        "title": title or loaded.source,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "version": __version__,
        "summary": report_summary,
        "default_columns": _select_default_columns(report_summary),
        "rows": rows,
        "errors": [e.to_dict() for e in loaded.errors],
    }


def render_html_report(
    loaded: LoadResult,
    *,
    title: str | None = None,
    max_depth: int = 4,
    summary: dict[str, Any] | None = None,
) -> str:
    """Render a complete, single-file, offline interactive HTML viewer."""
    payload = build_report_payload(loaded, title=title, max_depth=max_depth, summary=summary)
    page_title = html.escape(payload["title"])
    data_json = safe_json_for_script(payload)
    return _HTML_TEMPLATE.replace("__PAGE_TITLE__", page_title).replace("__PAYLOAD_JSON__", data_json)


_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>jsonlpeek — __PAGE_TITLE__</title>
<style>
  :root {
    --bg: #f6f8fa;
    --surface: #ffffff;
    --surface-alt: #f0f3f6;
    --border: #d8dee4;
    --text: #1f2328;
    --muted: #59636e;
    --accent: #0969da;
    --accent-soft: #ddf4ff;
    --ok: #1a7f37;
    --ok-soft: #dafbe1;
    --warn: #9a6700;
    --warn-soft: #fff8c5;
    --err: #cf222e;
    --err-soft: #ffebe9;
    --debug: #59636e;
    --debug-soft: #eaeef2;
    --code-bg: #f6f8fa;
    --tok-key: #0550ae;
    --tok-str: #0a3069;
    --tok-num: #116329;
    --tok-bool: #8250df;
    --tok-null: #6e7781;
    --shadow: 0 1px 2px rgba(31, 35, 40, 0.06);
    --radius: 10px;
    --mono: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, "Liberation Mono", monospace;
    --sans: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  }
  [data-theme="dark"] {
    --bg: #0d1117;
    --surface: #161b22;
    --surface-alt: #1f2630;
    --border: #30363d;
    --text: #e6edf3;
    --muted: #8b949e;
    --accent: #58a6ff;
    --accent-soft: rgba(56, 139, 253, 0.16);
    --ok: #3fb950;
    --ok-soft: rgba(46, 160, 67, 0.16);
    --warn: #d29922;
    --warn-soft: rgba(187, 128, 9, 0.18);
    --err: #f85149;
    --err-soft: rgba(248, 81, 73, 0.18);
    --debug: #8b949e;
    --debug-soft: rgba(139, 148, 158, 0.15);
    --code-bg: #0d1117;
    --tok-key: #79c0ff;
    --tok-str: #a5d6ff;
    --tok-num: #7ee787;
    --tok-bool: #d2a8ff;
    --tok-null: #8b949e;
    --shadow: 0 1px 3px rgba(0, 0, 0, 0.35);
  }
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; background: var(--bg); color: var(--text); font-family: var(--sans); font-size: 14px; line-height: 1.45; }
  a { color: var(--accent); text-decoration: none; }
  code, pre { font-family: var(--mono); }
  button, select, input { font-family: inherit; font-size: 13px; color: var(--text); }
  .wrap { max-width: 1440px; margin: 0 auto; padding: 20px 24px 48px; }
  header { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 18px; }
  .brand { display: flex; align-items: center; gap: 12px; min-width: 0; }
  .logo { background: var(--accent); color: #fff; font-family: var(--mono); font-weight: 700; font-size: 13px; padding: 6px 9px; border-radius: 8px; letter-spacing: -0.02em; }
  .title-block { min-width: 0; }
  .title-block h1 { margin: 0; font-size: 19px; font-weight: 650; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 680px; }
  .subtitle { color: var(--muted); font-size: 12px; margin-top: 2px; }
  .header-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .btn { background: var(--surface); border: 1px solid var(--border); border-radius: 7px; padding: 6px 11px; cursor: pointer; box-shadow: var(--shadow); display: inline-flex; align-items: center; gap: 6px; font-weight: 500; transition: background 0.12s, border-color 0.12s; }
  .btn:hover { background: var(--surface-alt); border-color: var(--muted); }
  .btn.active { background: var(--accent-soft); border-color: var(--accent); color: var(--accent); }
  .banner { background: var(--warn-soft); color: var(--warn); border: 1px solid var(--border); border-radius: 8px; padding: 8px 12px; margin-bottom: 14px; font-size: 13px; }
  .kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; margin-bottom: 16px; }
  .kpi { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 14px 16px; box-shadow: var(--shadow); }
  .kpi-label { font-size: 11px; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); font-weight: 600; }
  .kpi-val { font-size: 24px; font-weight: 700; margin-top: 4px; font-variant-numeric: tabular-nums; }
  .kpi-sub { font-size: 12px; color: var(--muted); margin-top: 2px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .kpi-val.err { color: var(--err); }
  .charts { display: grid; grid-template-columns: minmax(0, 2fr) minmax(260px, 1fr); gap: 12px; margin-bottom: 18px; }
  @media (max-width: 900px) { .charts { grid-template-columns: 1fr; } }
  .panel { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 14px 16px; box-shadow: var(--shadow); }
  .panel-title { font-size: 12px; font-weight: 650; color: var(--muted); text-transform: uppercase; letter-spacing: 0.04em; margin: 0 0 10px; display: flex; justify-content: space-between; align-items: center; }
  .chart-svg { width: 100%; height: 126px; display: block; }
  .bar-rect { fill: var(--accent); opacity: 0.82; transition: opacity 0.12s; cursor: pointer; }
  .bar-rect:hover { opacity: 1; }
  .bar-rect.selected { fill: var(--warn); opacity: 1; }
  .axis-label { font-size: 10px; fill: var(--muted); font-family: var(--mono); }
  .dist-list { display: flex; flex-direction: column; gap: 7px; }
  .dist-row { display: grid; grid-template-columns: minmax(64px, auto) 1fr auto; gap: 8px; align-items: center; cursor: pointer; padding: 3px 6px; border-radius: 6px; transition: background 0.1s; }
  .dist-row:hover { background: var(--surface-alt); }
  .dist-row.selected { background: var(--accent-soft); outline: 1px solid var(--accent); }
  .dist-track { height: 8px; background: var(--surface-alt); border-radius: 99px; overflow: hidden; }
  .dist-fill { height: 100%; border-radius: 99px; background: var(--accent); }
  .dist-fill.lvl-error { background: var(--err); }
  .dist-fill.lvl-warn { background: var(--warn); }
  .dist-fill.lvl-info { background: var(--accent); }
  .dist-fill.lvl-ok { background: var(--ok); }
  .dist-fill.lvl-debug { background: var(--debug); }
  .dist-count { font-family: var(--mono); font-size: 12px; color: var(--muted); font-variant-numeric: tabular-nums; }
  .badge { display: inline-block; font-size: 11px; font-weight: 600; font-family: var(--mono); padding: 2px 7px; border-radius: 99px; background: var(--debug-soft); color: var(--debug); white-space: nowrap; }
  .badge.lvl-error { background: var(--err-soft); color: var(--err); }
  .badge.lvl-warn { background: var(--warn-soft); color: var(--warn); }
  .badge.lvl-info { background: var(--accent-soft); color: var(--accent); }
  .badge.lvl-ok { background: var(--ok-soft); color: var(--ok); }
  .tabs { display: flex; gap: 4px; border-bottom: 1px solid var(--border); margin-bottom: 14px; }
  .tab { background: none; border: none; border-bottom: 2px solid transparent; padding: 8px 14px; cursor: pointer; font-weight: 600; color: var(--muted); font-size: 13px; margin-bottom: -1px; }
  .tab:hover { color: var(--text); }
  .tab.active { color: var(--accent); border-bottom-color: var(--accent); }
  .tab-count { background: var(--surface-alt); color: var(--muted); padding: 1px 6px; border-radius: 99px; font-size: 11px; margin-left: 5px; }
  .toolbar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 10px; }
  .search-wrap { flex: 1 1 260px; position: relative; }
  .search-wrap input { width: 100%; background: var(--surface); border: 1px solid var(--border); border-radius: 7px; padding: 7px 36px 7px 11px; box-shadow: var(--shadow); }
  .search-wrap input:focus { outline: 2px solid var(--accent-soft); border-color: var(--accent); }
  .kbd { position: absolute; right: 9px; top: 50%; transform: translateY(-50%); font-family: var(--mono); font-size: 11px; color: var(--muted); border: 1px solid var(--border); border-radius: 4px; padding: 0 5px; background: var(--surface-alt); }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; margin-bottom: 10px; }
  .chip { display: inline-flex; align-items: center; gap: 5px; background: var(--accent-soft); color: var(--accent); border: 1px solid transparent; border-radius: 99px; padding: 3px 9px; font-size: 12px; font-family: var(--mono); }
  .chip button { background: none; border: none; color: inherit; cursor: pointer; font-size: 13px; padding: 0 2px; line-height: 1; }
  .table-shell { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); overflow: hidden; box-shadow: var(--shadow); }
  .table-scroll { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; }
  th, td { text-align: left; padding: 8px 11px; border-bottom: 1px solid var(--border); vertical-align: top; }
  th { background: var(--surface-alt); font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); font-weight: 650; position: sticky; top: 0; white-space: nowrap; cursor: pointer; user-select: none; }
  th:hover { color: var(--text); }
  tbody tr { cursor: pointer; transition: background 0.08s; }
  tbody tr:hover { background: var(--surface-alt); }
  tbody tr.active-row { background: var(--accent-soft); }
  td.cell-line { color: var(--muted); font-family: var(--mono); font-size: 11px; width: 48px; text-align: right; }
  td.cell-val { max-width: 340px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: var(--mono); font-size: 12px; }
  .cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(360px, 1fr)); gap: 10px; }
  .card { background: var(--surface); border: 1px solid var(--border); border-radius: var(--radius); padding: 12px 14px; cursor: pointer; box-shadow: var(--shadow); transition: border-color 0.12s; }
  .card:hover { border-color: var(--accent); }
  .card-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; }
  .card-kv { display: grid; grid-template-columns: auto 1fr; gap: 3px 10px; font-family: var(--mono); font-size: 12px; }
  .card-k { color: var(--muted); }
  .card-v { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .pager { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; margin-top: 12px; color: var(--muted); font-size: 12px; }
  .pager-controls { display: flex; align-items: center; gap: 6px; }
  .pager select { background: var(--surface); border: 1px solid var(--border); border-radius: 6px; padding: 4px 8px; }
  .col-picker-wrap { position: relative; }
  .col-menu { position: absolute; right: 0; top: calc(100% + 4px); background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 8px; min-width: 220px; max-height: 300px; overflow-y: auto; box-shadow: 0 8px 24px rgba(0, 0, 0, 0.18); z-index: 30; }
  .col-menu label { display: flex; align-items: center; gap: 7px; padding: 4px 6px; border-radius: 5px; cursor: pointer; font-family: var(--mono); font-size: 12px; }
  .col-menu label:hover { background: var(--surface-alt); }
  .cov-bar { width: 72px; height: 7px; background: var(--surface-alt); border-radius: 99px; overflow: hidden; display: inline-block; vertical-align: middle; margin-right: 6px; }
  .cov-fill { height: 100%; background: var(--ok); }
  .top-pill { display: inline-block; background: var(--surface-alt); border: 1px solid var(--border); border-radius: 6px; padding: 1px 6px; margin: 1px 4px 1px 0; font-family: var(--mono); font-size: 11px; cursor: pointer; }
  .top-pill:hover { border-color: var(--accent); color: var(--accent); }
  .backdrop { position: fixed; inset: 0; background: rgba(0, 0, 0, 0.36); z-index: 40; display: none; }
  .backdrop.open { display: block; }
  .drawer { position: fixed; top: 0; right: 0; bottom: 0; width: min(620px, 95vw); background: var(--surface); border-left: 1px solid var(--border); z-index: 50; display: flex; flex-direction: column; transform: translateX(100%); transition: transform 0.16s ease-out; box-shadow: -8px 0 28px rgba(0, 0, 0, 0.22); }
  .drawer.open { transform: translateX(0); }
  .drawer-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 14px 18px; border-bottom: 1px solid var(--border); }
  .drawer-head h2 { margin: 0; font-size: 15px; font-weight: 650; }
  .drawer-body { overflow-y: auto; padding: 16px 18px; flex: 1; }
  .json-pre { background: var(--code-bg); border: 1px solid var(--border); border-radius: 8px; padding: 12px 14px; font-size: 12.5px; line-height: 1.5; overflow-x: auto; margin: 0 0 16px; white-space: pre-wrap; word-break: break-word; }
  .tok-key { color: var(--tok-key); }
  .tok-str { color: var(--tok-str); }
  .tok-num { color: var(--tok-num); }
  .tok-bool { color: var(--tok-bool); font-weight: 600; }
  .tok-null { color: var(--tok-null); font-style: italic; }
  .empty { text-align: center; padding: 36px 18px; color: var(--muted); }
  .hidden { display: none !important; }
  footer { margin-top: 24px; color: var(--muted); font-size: 12px; display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px; }
  .hint { font-family: var(--mono); font-size: 11px; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div class="brand">
      <div class="logo">jsonlpeek</div>
      <div class="title-block">
        <h1 id="report-title"></h1>
        <div class="subtitle" id="report-subtitle"></div>
      </div>
    </div>
    <div class="header-actions">
      <button class="btn" id="btn-export" type="button" title="Download currently filtered records as JSONL">Export filtered</button>
      <button class="btn" id="btn-theme" type="button" title="Toggle light/dark theme">Theme</button>
    </div>
  </header>

  <div id="truncated-banner" class="banner hidden"></div>
  <section class="kpis" id="kpis"></section>
  <section class="charts" id="charts"></section>

  <div class="tabs" role="tablist">
    <button class="tab active" data-tab="records" type="button">Records<span class="tab-count" id="tab-records-count">0</span></button>
    <button class="tab" data-tab="schema" type="button">Schema<span class="tab-count" id="tab-schema-count">0</span></button>
    <button class="tab hidden" data-tab="errors" id="tab-errors-btn" type="button">Parse Errors<span class="tab-count" id="tab-errors-count">0</span></button>
  </div>

  <section id="pane-records">
    <div class="toolbar">
      <div class="search-wrap">
        <input id="search-input" type="search" placeholder="Search text, regex, or field=value (e.g. status>=500 msg~timeout)..." autocomplete="off">
        <span class="kbd">/</span>
      </div>
      <button class="btn active" id="btn-view-table" type="button">Table</button>
      <button class="btn" id="btn-view-cards" type="button">Cards</button>
      <div class="col-picker-wrap">
        <button class="btn" id="btn-cols" type="button">Columns</button>
        <div class="col-menu hidden" id="col-menu"></div>
      </div>
    </div>
    <div class="chips hidden" id="active-chips"></div>
    <div id="records-container"></div>
    <div class="pager" id="pager"></div>
  </section>

  <section id="pane-schema" class="hidden">
    <div class="table-shell">
      <div class="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Field</th>
              <th>Types</th>
              <th>Coverage</th>
              <th>Nulls</th>
              <th>Unique</th>
              <th>Distribution / Top Values</th>
            </tr>
          </thead>
          <tbody id="schema-body"></tbody>
        </table>
      </div>
    </div>
  </section>

  <section id="pane-errors" class="hidden">
    <div class="table-shell">
      <div class="table-scroll">
        <table>
          <thead>
            <tr>
              <th style="width:72px;">Line</th>
              <th style="width:240px;">Error</th>
              <th>Raw snippet</th>
            </tr>
          </thead>
          <tbody id="errors-body"></tbody>
        </table>
      </div>
    </div>
  </section>

  <footer>
    <span>Generated offline with <strong>jsonlpeek</strong> — zero external network requests.</span>
    <span class="hint">Shortcuts: / search &middot; j/k next/prev row &middot; Esc close drawer</span>
  </footer>
</div>

<div class="backdrop" id="backdrop"></div>
<aside class="drawer" id="drawer" aria-label="Record inspector">
  <div class="drawer-head">
    <h2 id="drawer-title">Record</h2>
    <div style="display:flex;gap:6px;">
      <button class="btn" id="btn-prev-row" type="button" title="Previous record (k)">Prev</button>
      <button class="btn" id="btn-next-row" type="button" title="Next record (j)">Next</button>
      <button class="btn" id="btn-copy-json" type="button">Copy JSON</button>
      <button class="btn" id="btn-close-drawer" type="button">Close</button>
    </div>
  </div>
  <div class="drawer-body" id="drawer-body"></div>
</aside>

<script id="jsonlpeek-data" type="application/json">__PAYLOAD_JSON__</script>
<script>
(function () {
  "use strict";
  const PAYLOAD = JSON.parse(document.getElementById("jsonlpeek-data").textContent);
  const SUMMARY = PAYLOAD.summary || {};
  const ALL_ROWS = PAYLOAD.rows || [];
  const ERRORS = PAYLOAD.errors || [];
  const ALL_FIELDS = (SUMMARY.fields || []).map(f => f.path);

  const state = {
    tab: "records",
    view: "table",
    search: "",
    filters: [],
    bucketIdx: null,
    sortField: null,
    sortDir: "asc",
    visibleCols: (PAYLOAD.default_columns || []).slice(),
    page: 1,
    pageSize: 50,
    selectedIdx: -1,
    filtered: ALL_ROWS.slice(),
  };

  function el(tag, attrs, children) {
    const node = document.createElement(tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        if (k === "class") node.className = v;
        else if (k === "text") node.textContent = v;
        else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
        else if (v !== null && v !== undefined) node.setAttribute(k, String(v));
      }
    }
    if (children) {
      for (const ch of children) {
        if (ch !== null && ch !== undefined) node.appendChild(typeof ch === "string" ? document.createTextNode(ch) : ch);
      }
    }
    return node;
  }

  function levelClass(val) {
    const s = String(val || "").toLowerCase();
    if (["error", "err", "fatal", "crit", "critical", "fail", "failed", "panic"].includes(s)) return "lvl-error";
    if (["warn", "warning", "degraded", "retry", "timeout"].includes(s)) return "lvl-warn";
    if (["info", "information", "notice"].includes(s)) return "lvl-info";
    if (["ok", "pass", "passed", "success", "200", "201", "204"].includes(s)) return "lvl-ok";
    if (s.startsWith("5")) return "lvl-error";
    if (s.startsWith("4")) return "lvl-warn";
    if (s.startsWith("2")) return "lvl-ok";
    return "lvl-debug";
  }

  function formatVal(v) {
    if (v === undefined) return "";
    if (v === null) return "null";
    if (typeof v === "object") return JSON.stringify(v);
    return String(v);
  }

  function formatDuration(sec) {
    if (sec === null || sec === undefined || Number.isNaN(sec)) return "—";
    if (sec < 60) return sec.toFixed(sec < 10 ? 1 : 0) + "s";
    if (sec < 3600) return (sec / 60).toFixed(1) + "m";
    if (sec < 86400) return (sec / 3600).toFixed(1) + "h";
    return (sec / 86400).toFixed(1) + "d";
  }

  function parseTimestampMs(v) {
    if (typeof v === "number" && Number.isFinite(v)) {
      if (v >= 946684800 && v <= 4102444800) return v * 1000;
      if (v >= 946684800000 && v <= 4102444800000) return v;
      return null;
    }
    if (typeof v === "string" && v.length >= 10 && v.slice(0, 10).includes("-")) {
      const ms = Date.parse(v);
      return Number.isNaN(ms) ? null : ms;
    }
    return null;
  }

  function parseQueryTokens(text) {
    const tokens = [];
    const free = [];
    const parts = text.match(/(?:[^\s"']+|"[^"]*"|'[^']*')+/g) || [];
    for (const part of parts) {
      const m = part.match(/^([A-Za-z0-9_.\-$]+)(>=|<=|!=|!~|==|=|>|<|~)(.+)$/);
      if (m) {
        let val = m[3];
        if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) {
          val = val.slice(1, -1);
        }
        tokens.push({ field: m[1], op: m[2] === "==" ? "=" : m[2], value: val });
      } else {
        free.push(part);
      }
    }
    return { tokens, free: free.join(" ") };
  }

  function evalToken(row, tok) {
    const actual = row.flat[tok.field];
    const hasVal = actual !== undefined;
    if (tok.op === "!=" || tok.op === "!~") {
      if (!hasVal) return true;
    } else if (!hasVal) {
      return false;
    }
    if (tok.op === "=" || tok.op === "!=") {
      const numA = typeof actual === "number" ? actual : NaN;
      const numE = tok.value !== "" && !Number.isNaN(Number(tok.value)) ? Number(tok.value) : NaN;
      let eq;
      if (actual === null) eq = tok.value.toLowerCase() === "null";
      else if (typeof actual === "boolean") eq = String(actual) === tok.value.toLowerCase();
      else if (!Number.isNaN(numA) && !Number.isNaN(numE)) eq = numA === numE;
      else eq = String(actual) === tok.value;
      return tok.op === "=" ? eq : !eq;
    }
    if ([">", ">=", "<", "<="].includes(tok.op)) {
      if (actual === null) return false;
      const numA = typeof actual === "number" ? actual : NaN;
      const numE = tok.value !== "" && !Number.isNaN(Number(tok.value)) ? Number(tok.value) : NaN;
      const l = !Number.isNaN(numA) && !Number.isNaN(numE) ? numA : String(actual);
      const r = !Number.isNaN(numA) && !Number.isNaN(numE) ? numE : tok.value;
      if (tok.op === ">") return l > r;
      if (tok.op === ">=") return l >= r;
      if (tok.op === "<") return l < r;
      if (tok.op === "<=") return l <= r;
    }
    let rx;
    try { rx = new RegExp(tok.value, "i"); } catch (e) { rx = new RegExp(tok.value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "i"); }
    const hit = rx.test(formatVal(actual));
    return tok.op === "~" ? hit : !hit;
  }

  // Theme
  function applyTheme(t) {
    document.documentElement.setAttribute("data-theme", t);
    try { localStorage.setItem("jsonlpeek-theme", t); } catch (e) {}
  }
  const savedTheme = (() => { try { return localStorage.getItem("jsonlpeek-theme"); } catch (e) { return null; } })();
  const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  applyTheme(savedTheme || (prefersDark ? "dark" : "light"));
  document.getElementById("btn-theme").addEventListener("click", () => {
    const cur = document.documentElement.getAttribute("data-theme");
    applyTheme(cur === "dark" ? "light" : "dark");
  });

  // Header & KPIs
  document.getElementById("report-title").textContent = PAYLOAD.title;
  document.getElementById("report-subtitle").textContent =
    "Source: " + (SUMMARY.source || "") + "  ·  Generated " + (PAYLOAD.generated_at || "") + "  ·  jsonlpeek v" + (PAYLOAD.version || "");

  if (SUMMARY.truncated) {
    const b = document.getElementById("truncated-banner");
    b.textContent = "Note: Input was truncated to " + ALL_ROWS.length.toLocaleString() + " records (--max-rows). Statistics reflect loaded rows.";
    b.classList.remove("hidden");
  }

  function renderKpis() {
    const wrap = document.getElementById("kpis");
    wrap.textContent = "";
    const cards = [
      { label: "Records", val: (SUMMARY.total_records || 0).toLocaleString(), sub: (SUMMARY.blank_lines || 0) + " blank lines skipped" },
      { label: "Schema Fields", val: (SUMMARY.field_count || 0).toLocaleString(), sub: "flattened dot-paths" },
      { label: "Parse Errors", val: (SUMMARY.parse_errors || 0).toLocaleString(), sub: SUMMARY.parse_errors ? "see Parse Errors tab" : "clean JSONL", cls: SUMMARY.parse_errors ? "err" : "" },
    ];
    if (SUMMARY.time_range) {
      cards.push({
        label: "Time Span",
        val: formatDuration(SUMMARY.time_range.duration_seconds),
        sub: SUMMARY.time_range.field + " · " + SUMMARY.time_range.count.toLocaleString() + " timestamps",
      });
    }
    const lc = SUMMARY.level_counts || [];
    if (lc.length && SUMMARY.level_field) {
      const errBucket = lc.filter(i => levelClass(i.value) === "lvl-error").reduce((s, i) => s + i.count, 0);
      if (errBucket > 0) {
        const pct = SUMMARY.total_records ? ((errBucket / SUMMARY.total_records) * 100).toFixed(1) : "0.0";
        cards.push({ label: "Errors (" + SUMMARY.level_field + ")", val: errBucket.toLocaleString(), sub: pct + "% of records", cls: "err" });
      } else {
        cards.push({ label: "Top " + SUMMARY.level_field, val: lc[0].value, sub: lc[0].count.toLocaleString() + " records" });
      }
    }
    for (const c of cards) {
      wrap.appendChild(el("div", { class: "kpi" }, [
        el("div", { class: "kpi-label", text: c.label }),
        el("div", { class: "kpi-val" + (c.cls ? " " + c.cls : ""), text: c.val }),
        el("div", { class: "kpi-sub", text: c.sub }),
      ]));
    }
  }

  function renderCharts() {
    const wrap = document.getElementById("charts");
    wrap.textContent = "";
    const timeline = SUMMARY.timeline || [];
    const lc = SUMMARY.level_counts || [];
    if (!timeline.length && !lc.length) {
      wrap.classList.add("hidden");
      return;
    }

    const tlPanel = el("div", { class: "panel" }, [
      el("div", { class: "panel-title" }, [
        el("span", { text: "Timeline" + (SUMMARY.timestamp_field ? " (" + SUMMARY.timestamp_field + ")" : "") }),
        state.bucketIdx !== null
          ? el("button", { class: "btn", style: "padding:2px 7px;font-size:11px;", text: "Clear bucket", onclick: () => { state.bucketIdx = null; recomputeAndRender(); } })
          : el("span", { style: "font-weight:400;text-transform:none;font-size:11px;", text: timeline.length ? "Click a bar to filter" : "" }),
      ]),
    ]);

    if (timeline.length) {
      const W = 680, H = 122, padL = 28, padR = 10, padT = 8, padB = 22;
      const plotW = W - padL - padR, plotH = H - padT - padB;
      const maxC = Math.max(1, ...timeline.map(b => b.count));
      const svgNS = "http://www.w3.org/2000/svg";
      const svg = document.createElementNS(svgNS, "svg");
      svg.setAttribute("viewBox", "0 0 " + W + " " + H);
      svg.setAttribute("class", "chart-svg");

      const yMax = document.createElementNS(svgNS, "text");
      yMax.setAttribute("x", String(padL - 4));
      yMax.setAttribute("y", String(padT + 8));
      yMax.setAttribute("text-anchor", "end");
      yMax.setAttribute("class", "axis-label");
      yMax.textContent = String(maxC);
      svg.appendChild(yMax);

      const gap = 3;
      const bw = Math.max(4, (plotW - gap * (timeline.length - 1)) / timeline.length);
      timeline.forEach((b, idx) => {
        const bh = Math.max(b.count ? 2 : 0, (b.count / maxC) * plotH);
        const rect = document.createElementNS(svgNS, "rect");
        rect.setAttribute("x", String(padL + idx * (bw + gap)));
        rect.setAttribute("y", String(padT + plotH - bh));
        rect.setAttribute("width", String(bw));
        rect.setAttribute("height", String(bh));
        rect.setAttribute("rx", "2");
        rect.setAttribute("class", "bar-rect" + (state.bucketIdx === idx ? " selected" : ""));
        const tip = document.createElementNS(svgNS, "title");
        tip.textContent = b.label + " — " + b.count + " records";
        rect.appendChild(tip);
        rect.addEventListener("click", () => {
          state.bucketIdx = state.bucketIdx === idx ? null : idx;
          state.page = 1;
          recomputeAndRender();
        });
        svg.appendChild(rect);

        if (idx === 0 || idx === timeline.length - 1 || idx === Math.floor(timeline.length / 2)) {
          const lbl = document.createElementNS(svgNS, "text");
          lbl.setAttribute("x", String(padL + idx * (bw + gap) + bw / 2));
          lbl.setAttribute("y", String(H - 5));
          lbl.setAttribute("text-anchor", idx === 0 ? "start" : (idx === timeline.length - 1 ? "end" : "middle"));
          lbl.setAttribute("class", "axis-label");
          lbl.textContent = b.label;
          svg.appendChild(lbl);
        }
      });
      tlPanel.appendChild(svg);
    } else {
      tlPanel.appendChild(el("div", { class: "empty", text: "No timestamp field detected." }));
    }
    wrap.appendChild(tlPanel);

    const distPanel = el("div", { class: "panel" }, [
      el("div", { class: "panel-title" }, [
        el("span", { text: "Breakdown" + (SUMMARY.level_field ? " (" + SUMMARY.level_field + ")" : "") }),
        el("span", { style: "font-weight:400;text-transform:none;font-size:11px;", text: lc.length ? "Click to filter" : "" }),
      ]),
    ]);
    if (lc.length && SUMMARY.level_field) {
      const list = el("div", { class: "dist-list" });
      const maxC = Math.max(1, ...lc.map(i => i.count));
      for (const item of lc.slice(0, 7)) {
        const cls = levelClass(item.value);
        const isSel = state.filters.some(f => f.field === SUMMARY.level_field && f.value === item.value);
        const row = el("div", {
          class: "dist-row" + (isSel ? " selected" : ""),
          onclick: () => toggleFilter(SUMMARY.level_field, item.value),
        }, [
          el("span", { class: "badge " + cls, text: item.value }),
          el("div", { class: "dist-track" }, [
            el("div", { class: "dist-fill " + cls, style: "width:" + ((item.count / maxC) * 100).toFixed(1) + "%" }),
          ]),
          el("span", { class: "dist-count", text: item.count.toLocaleString() }),
        ]);
        list.appendChild(row);
      }
      distPanel.appendChild(list);
    } else {
      distPanel.appendChild(el("div", { class: "empty", text: "No level/status field detected." }));
    }
    wrap.appendChild(distPanel);
  }

  function toggleFilter(field, value) {
    const idx = state.filters.findIndex(f => f.field === field && f.value === value);
    if (idx >= 0) state.filters.splice(idx, 1);
    else state.filters.push({ field, value });
    state.page = 1;
    state.tab = "records";
    syncTabs();
    recomputeAndRender();
  }

  function applyFilters() {
    const { tokens, free } = parseQueryTokens(state.search.trim());
    let freeRx = null;
    if (free) {
      try { freeRx = new RegExp(free, "i"); } catch (e) { freeRx = new RegExp(free.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), "i"); }
    }
    const tsField = SUMMARY.timestamp_field;
    const bucket = state.bucketIdx !== null && (SUMMARY.timeline || [])[state.bucketIdx];
    const bStart = bucket ? Date.parse(bucket.start) : null;
    const bEnd = bucket ? Date.parse(bucket.end) : null;
    const isLastBucket = bucket && state.bucketIdx === SUMMARY.timeline.length - 1;

    let out = ALL_ROWS.filter(row => {
      if (bucket && tsField) {
        const ms = parseTimestampMs(row.flat[tsField]);
        if (ms === null || ms < bStart || (isLastBucket ? ms > bEnd : ms >= bEnd)) return false;
      }
      for (const f of state.filters) {
        if (formatVal(row.flat[f.field]) !== f.value) return false;
      }
      for (const tok of tokens) {
        if (!evalToken(row, tok)) return false;
      }
      if (freeRx && !freeRx.test(JSON.stringify(row.raw))) return false;
      return true;
    });

    if (state.sortField) {
      const f = state.sortField;
      const mult = state.sortDir === "desc" ? -1 : 1;
      out = out.slice().sort((a, b) => {
        const va = a.flat[f], vb = b.flat[f];
        const ma = va === undefined || va === null, mb = vb === undefined || vb === null;
        if (ma && mb) return 0;
        if (ma) return 1;
        if (mb) return -1;
        if (typeof va === "number" && typeof vb === "number") return (va - vb) * mult;
        return formatVal(va).localeCompare(formatVal(vb)) * mult;
      });
    }
    state.filtered = out;
    const maxPage = Math.max(1, Math.ceil(out.length / state.pageSize));
    if (state.page > maxPage) state.page = maxPage;
  }

  function renderChips() {
    const wrap = document.getElementById("active-chips");
    wrap.textContent = "";
    const hasAny = state.filters.length > 0 || state.bucketIdx !== null;
    wrap.classList.toggle("hidden", !hasAny);
    if (!hasAny) return;
    if (state.bucketIdx !== null) {
      const b = SUMMARY.timeline[state.bucketIdx];
      wrap.appendChild(el("span", { class: "chip" }, [
        "time=" + b.label,
        el("button", { type: "button", text: "×", onclick: () => { state.bucketIdx = null; recomputeAndRender(); } }),
      ]));
    }
    for (const f of state.filters) {
      wrap.appendChild(el("span", { class: "chip" }, [
        f.field + "=" + f.value,
        el("button", { type: "button", text: "×", onclick: () => toggleFilter(f.field, f.value) }),
      ]));
    }
    wrap.appendChild(el("button", {
      class: "btn",
      style: "padding:2px 8px;font-size:11px;",
      type: "button",
      text: "Clear all",
      onclick: () => { state.filters = []; state.bucketIdx = null; state.search = ""; document.getElementById("search-input").value = ""; recomputeAndRender(); },
    }));
  }

  function renderRecords() {
    const container = document.getElementById("records-container");
    container.textContent = "";
    document.getElementById("tab-records-count").textContent = state.filtered.length.toLocaleString();

    if (!state.filtered.length) {
      container.appendChild(el("div", { class: "table-shell empty", text: "No records match the current filters." }));
      document.getElementById("pager").textContent = "";
      return;
    }

    const start = (state.page - 1) * state.pageSize;
    const end = Math.min(state.filtered.length, start + state.pageSize);
    const slice = state.filtered.slice(start, end);
    const cols = state.visibleCols.length ? state.visibleCols : ALL_FIELDS.slice(0, 6);
    const lf = SUMMARY.level_field;

    if (state.view === "table") {
      const theadRow = el("tr");
      theadRow.appendChild(el("th", { text: "#", style: "width:48px;text-align:right;cursor:default;" }));
      for (const col of cols) {
        const indicator = state.sortField === col ? (state.sortDir === "asc" ? " ▲" : " ▼") : "";
        theadRow.appendChild(el("th", {
          text: col + indicator,
          onclick: () => {
            if (state.sortField === col) state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
            else { state.sortField = col; state.sortDir = "asc"; }
            recomputeAndRender();
          },
        }));
      }
      const tbody = el("tbody");
      slice.forEach((row, i) => {
        const globalIdx = start + i;
        const tr = el("tr", {
          class: state.selectedIdx === globalIdx ? "active-row" : "",
          onclick: () => openDrawer(globalIdx),
        });
        tr.appendChild(el("td", { class: "cell-line", text: String(row.line) }));
        for (const col of cols) {
          const v = row.flat[col];
          if (col === lf && v !== undefined && v !== null) {
            const td = el("td");
            td.appendChild(el("span", { class: "badge " + levelClass(v), text: formatVal(v) }));
            tr.appendChild(td);
          } else {
            const s = formatVal(v);
            tr.appendChild(el("td", { class: "cell-val", title: s, text: s }));
          }
        }
        tbody.appendChild(tr);
      });
      const table = el("table", null, [el("thead", null, [theadRow]), tbody]);
      container.appendChild(el("div", { class: "table-shell" }, [el("div", { class: "table-scroll" }, [table])]));
    } else {
      const grid = el("div", { class: "cards" });
      slice.forEach((row, i) => {
        const globalIdx = start + i;
        const head = el("div", { class: "card-head" }, [
          el("span", { style: "font-family:var(--mono);font-size:11px;color:var(--muted);", text: "line " + row.line }),
        ]);
        if (lf && row.flat[lf] !== undefined) {
          head.appendChild(el("span", { class: "badge " + levelClass(row.flat[lf]), text: formatVal(row.flat[lf]) }));
        }
        const kv = el("div", { class: "card-kv" });
        for (const col of cols) {
          if (col === lf) continue;
          const v = row.flat[col];
          if (v === undefined) continue;
          const s = formatVal(v);
          kv.appendChild(el("div", { class: "card-k", text: col }));
          kv.appendChild(el("div", { class: "card-v", title: s, text: s }));
        }
        grid.appendChild(el("div", { class: "card", onclick: () => openDrawer(globalIdx) }, [head, kv]));
      });
      container.appendChild(grid);
    }

    const totalPages = Math.max(1, Math.ceil(state.filtered.length / state.pageSize));
    const pager = document.getElementById("pager");
    pager.textContent = "";
    pager.appendChild(el("div", {
      text: "Showing " + (start + 1).toLocaleString() + "–" + end.toLocaleString() + " of " + state.filtered.length.toLocaleString() + " records",
    }));
    const sel = el("select", {
      onchange: e => { state.pageSize = Number(e.target.value); state.page = 1; renderRecords(); },
    }, [50, 100, 250].map(n => el("option", { value: String(n), text: n + " / page", selected: state.pageSize === n ? "selected" : null })));
    const controls = el("div", { class: "pager-controls" }, [
      sel,
      el("button", { class: "btn", type: "button", text: "Prev", disabled: state.page <= 1 ? "disabled" : null, onclick: () => { if (state.page > 1) { state.page--; renderRecords(); } } }),
      el("span", { text: "Page " + state.page + " / " + totalPages }),
      el("button", { class: "btn", type: "button", text: "Next", disabled: state.page >= totalPages ? "disabled" : null, onclick: () => { if (state.page < totalPages) { state.page++; renderRecords(); } } }),
    ]);
    pager.appendChild(controls);
  }

  function renderSchema() {
    const tbody = document.getElementById("schema-body");
    tbody.textContent = "";
    const fields = SUMMARY.fields || [];
    document.getElementById("tab-schema-count").textContent = fields.length.toLocaleString();
    for (const f of fields) {
      const tr = el("tr");
      tr.appendChild(el("td", { style: "font-family:var(--mono);font-weight:600;", text: f.path }));
      const typeCell = el("td");
      for (const t of Object.keys(f.types || {})) {
        typeCell.appendChild(el("span", { class: "badge", style: "margin-right:4px;", text: t }));
      }
      tr.appendChild(typeCell);
      const pct = Math.round((f.coverage || 0) * 100);
      tr.appendChild(el("td", null, [
        el("span", { class: "cov-bar" }, [el("span", { class: "cov-fill", style: "width:" + pct + "%" })]),
        el("span", { style: "font-family:var(--mono);font-size:12px;", text: pct + "%" }),
      ]));
      tr.appendChild(el("td", { style: "font-family:var(--mono);", text: String(f.nulls || 0) }));
      tr.appendChild(el("td", { style: "font-family:var(--mono);", text: String(f.unique || 0) + (f.unique_capped ? "+" : "") }));
      const distCell = el("td");
      if (f.numeric) {
        distCell.appendChild(el("div", {
          style: "font-family:var(--mono);font-size:12px;margin-bottom:3px;",
          text: "min=" + f.numeric.min + "  mean=" + f.numeric.mean + "  p50=" + f.numeric.p50 + "  p95=" + f.numeric.p95 + "  max=" + f.numeric.max,
        }));
      }
      for (const tv of (f.top_values || []).slice(0, 5)) {
        distCell.appendChild(el("span", {
          class: "top-pill",
          title: "Filter by " + f.path + "=" + tv.value,
          text: (tv.value.length > 28 ? tv.value.slice(0, 27) + "…" : tv.value) + " (" + tv.count + ")",
          onclick: () => toggleFilter(f.path, tv.value),
        }));
      }
      tr.appendChild(distCell);
      tbody.appendChild(tr);
    }
  }

  function renderErrors() {
    const btn = document.getElementById("tab-errors-btn");
    if (!ERRORS.length) {
      btn.classList.add("hidden");
      return;
    }
    btn.classList.remove("hidden");
    document.getElementById("tab-errors-count").textContent = String(ERRORS.length);
    const tbody = document.getElementById("errors-body");
    tbody.textContent = "";
    for (const err of ERRORS) {
      tbody.appendChild(el("tr", null, [
        el("td", { class: "cell-line", text: String(err.line_number) }),
        el("td", { style: "color:var(--err);font-weight:500;", text: err.message }),
        el("td", { style: "font-family:var(--mono);font-size:12px;word-break:break-all;", text: err.raw }),
      ]));
    }
  }

  function renderColMenu() {
    const menu = document.getElementById("col-menu");
    menu.textContent = "";
    for (const field of ALL_FIELDS) {
      const checked = state.visibleCols.includes(field);
      const cb = el("input", {
        type: "checkbox",
        checked: checked ? "checked" : null,
        onchange: () => {
          if (cb.checked) {
            if (!state.visibleCols.includes(field)) state.visibleCols.push(field);
          } else {
            state.visibleCols = state.visibleCols.filter(c => c !== field);
          }
          renderRecords();
        },
      });
      menu.appendChild(el("label", null, [cb, field]));
    }
  }

  // Safe DOM-based JSON syntax highlighter (zero innerHTML).
  function appendHighlightedJson(parent, value, indent) {
    const pad = "  ".repeat(indent);
    const padNext = "  ".repeat(indent + 1);
    if (value === null) {
      parent.appendChild(el("span", { class: "tok-null", text: "null" }));
      return;
    }
    if (typeof value === "boolean") {
      parent.appendChild(el("span", { class: "tok-bool", text: String(value) }));
      return;
    }
    if (typeof value === "number") {
      parent.appendChild(el("span", { class: "tok-num", text: String(value) }));
      return;
    }
    if (typeof value === "string") {
      parent.appendChild(el("span", { class: "tok-str", text: JSON.stringify(value) }));
      return;
    }
    if (Array.isArray(value)) {
      if (!value.length) { parent.appendChild(document.createTextNode("[]")); return; }
      parent.appendChild(document.createTextNode("[\n"));
      value.forEach((item, i) => {
        parent.appendChild(document.createTextNode(padNext));
        appendHighlightedJson(parent, item, indent + 1);
        parent.appendChild(document.createTextNode(i < value.length - 1 ? ",\n" : "\n"));
      });
      parent.appendChild(document.createTextNode(pad + "]"));
      return;
    }
    const entries = Object.entries(value);
    if (!entries.length) { parent.appendChild(document.createTextNode("{}")); return; }
    parent.appendChild(document.createTextNode("{\n"));
    entries.forEach(([k, v], i) => {
      parent.appendChild(document.createTextNode(padNext));
      parent.appendChild(el("span", { class: "tok-key", text: JSON.stringify(k) }));
      parent.appendChild(document.createTextNode(": "));
      appendHighlightedJson(parent, v, indent + 1);
      parent.appendChild(document.createTextNode(i < entries.length - 1 ? ",\n" : "\n"));
    });
    parent.appendChild(document.createTextNode(pad + "}"));
  }

  function openDrawer(globalIdx) {
    if (globalIdx < 0 || globalIdx >= state.filtered.length) return;
    state.selectedIdx = globalIdx;
    const row = state.filtered[globalIdx];
    document.getElementById("drawer-title").textContent = "Record — line " + row.line + " (" + (globalIdx + 1) + " / " + state.filtered.length + ")";
    const body = document.getElementById("drawer-body");
    body.textContent = "";

    const pre = el("pre", { class: "json-pre" });
    appendHighlightedJson(pre, row.raw, 0);
    body.appendChild(pre);

    const flatTitle = el("div", { class: "panel-title", text: "Flattened Fields (click value to filter)" });
    body.appendChild(flatTitle);
    const kv = el("div", { class: "table-shell" });
    const tbl = el("table");
    const tb = el("tbody");
    for (const [k, v] of Object.entries(row.flat).sort((a, b) => a[0].localeCompare(b[0]))) {
      const s = formatVal(v);
      tb.appendChild(el("tr", {
        onclick: () => { closeDrawer(); toggleFilter(k, s); },
        title: "Click to filter by " + k + "=" + s,
      }, [
        el("td", { style: "font-family:var(--mono);font-size:12px;color:var(--muted);width:38%;", text: k }),
        el("td", { style: "font-family:var(--mono);font-size:12px;word-break:break-word;", text: s }),
      ]));
    }
    tbl.appendChild(tb);
    kv.appendChild(tbl);
    body.appendChild(kv);

    document.getElementById("backdrop").classList.add("open");
    document.getElementById("drawer").classList.add("open");
    renderRecords();
  }

  function closeDrawer() {
    document.getElementById("backdrop").classList.remove("open");
    document.getElementById("drawer").classList.remove("open");
    state.selectedIdx = -1;
    renderRecords();
  }

  function syncTabs() {
    document.querySelectorAll(".tab").forEach(btn => {
      btn.classList.toggle("active", btn.getAttribute("data-tab") === state.tab);
    });
    document.getElementById("pane-records").classList.toggle("hidden", state.tab !== "records");
    document.getElementById("pane-schema").classList.toggle("hidden", state.tab !== "schema");
    document.getElementById("pane-errors").classList.toggle("hidden", state.tab !== "errors");
  }

  function recomputeAndRender() {
    applyFilters();
    renderCharts();
    renderChips();
    renderRecords();
  }

  // Events
  document.querySelectorAll(".tab").forEach(btn => {
    btn.addEventListener("click", () => {
      state.tab = btn.getAttribute("data-tab");
      syncTabs();
    });
  });

  const searchInput = document.getElementById("search-input");
  let searchTimer = null;
  searchInput.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      state.search = searchInput.value;
      state.page = 1;
      recomputeAndRender();
    }, 100);
  });

  document.getElementById("btn-view-table").addEventListener("click", () => {
    state.view = "table";
    document.getElementById("btn-view-table").classList.add("active");
    document.getElementById("btn-view-cards").classList.remove("active");
    renderRecords();
  });
  document.getElementById("btn-view-cards").addEventListener("click", () => {
    state.view = "cards";
    document.getElementById("btn-view-cards").classList.add("active");
    document.getElementById("btn-view-table").classList.remove("active");
    renderRecords();
  });

  document.getElementById("btn-cols").addEventListener("click", e => {
    e.stopPropagation();
    document.getElementById("col-menu").classList.toggle("hidden");
  });
  document.addEventListener("click", e => {
    const wrap = document.querySelector(".col-picker-wrap");
    if (!wrap.contains(e.target)) document.getElementById("col-menu").classList.add("hidden");
  });

  document.getElementById("backdrop").addEventListener("click", closeDrawer);
  document.getElementById("btn-close-drawer").addEventListener("click", closeDrawer);
  document.getElementById("btn-prev-row").addEventListener("click", () => openDrawer(state.selectedIdx - 1));
  document.getElementById("btn-next-row").addEventListener("click", () => openDrawer(state.selectedIdx + 1));
  document.getElementById("btn-copy-json").addEventListener("click", () => {
    if (state.selectedIdx < 0) return;
    const text = JSON.stringify(state.filtered[state.selectedIdx].raw, null, 2);
    const btn = document.getElementById("btn-copy-json");
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(text).then(() => {
        btn.textContent = "Copied!";
        setTimeout(() => { btn.textContent = "Copy JSON"; }, 1200);
      }).catch(() => {});
    }
  });

  document.getElementById("btn-export").addEventListener("click", () => {
    const content = state.filtered.map(r => JSON.stringify(r.raw)).join("\n") + (state.filtered.length ? "\n" : "");
    const blob = new Blob([content], { type: "application/x-ndjson;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "filtered.jsonl";
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });

  document.addEventListener("keydown", e => {
    const tag = (e.target && e.target.tagName) || "";
    if (e.key === "/" && tag !== "INPUT" && tag !== "TEXTAREA") {
      e.preventDefault();
      state.tab = "records";
      syncTabs();
      searchInput.focus();
    } else if (e.key === "Escape") {
      document.getElementById("col-menu").classList.add("hidden");
      if (state.selectedIdx >= 0) closeDrawer();
    } else if (state.selectedIdx >= 0 && tag !== "INPUT" && tag !== "TEXTAREA") {
      if (e.key === "j") openDrawer(state.selectedIdx + 1);
      else if (e.key === "k") openDrawer(state.selectedIdx - 1);
    }
  });

  // Initial render
  renderKpis();
  renderSchema();
  renderErrors();
  renderColMenu();
  recomputeAndRender();
})();
</script>
</body>
</html>
"""
