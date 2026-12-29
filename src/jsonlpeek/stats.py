"""Schema inference, summary statistics, and terminal reporting for JSONL."""

from __future__ import annotations

import json
import math
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from .parser import (
    LoadResult,
    flatten_record,
    hashable_key,
    is_number,
    json_type_name,
    parse_timestamp,
)

TIMESTAMP_CANDIDATES = (
    "timestamp",
    "ts",
    "time",
    "@timestamp",
    "created_at",
    "date",
    "datetime",
    "event_time",
    "logged_at",
)

LEVEL_CANDIDATES = (
    "level",
    "severity",
    "lvl",
    "log_level",
    "status",
    "outcome",
    "result",
    "state",
)

_UNIQUE_CAP = 50_000


def percentile(sorted_values: list[float], pct: float) -> float:
    """Compute percentile (0..100) using linear interpolation on a sorted list."""
    if not sorted_values:
        return math.nan
    if len(sorted_values) == 1:
        return sorted_values[0]
    rank = (pct / 100.0) * (len(sorted_values) - 1)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return sorted_values[lo]
    weight = rank - lo
    return sorted_values[lo] * (1.0 - weight) + sorted_values[hi] * weight


@dataclass
class FieldStats:
    """Aggregated statistics for a single flattened field path."""

    path: str
    present_count: int = 0
    null_count: int = 0
    type_counts: Counter[str] = field(default_factory=Counter)
    value_counts: Counter[str] = field(default_factory=Counter)
    numeric_values: list[float] = field(default_factory=list)
    unique_overflow: bool = False

    def observe(self, value: Any) -> None:
        self.present_count += 1
        tname = json_type_name(value)
        self.type_counts[tname] += 1
        if value is None:
            self.null_count += 1
            return
        if is_number(value):
            val = float(value)
            if math.isfinite(val):
                self.numeric_values.append(val)
        if not self.unique_overflow:
            if len(self.value_counts) >= _UNIQUE_CAP:
                self.unique_overflow = True
            else:
                self.value_counts[hashable_key(value)] += 1

    def to_dict(self, total_records: int, *, top_n: int = 5) -> dict[str, Any]:
        coverage = (self.present_count / total_records) if total_records else 0.0
        result: dict[str, Any] = {
            "path": self.path,
            "present": self.present_count,
            "missing": max(0, total_records - self.present_count),
            "nulls": self.null_count,
            "coverage": round(coverage, 4),
            "types": dict(self.type_counts.most_common()),
            "unique": len(self.value_counts),
            "unique_capped": self.unique_overflow,
        }
        if self.numeric_values:
            svals = sorted(self.numeric_values)
            mean_val = sum(svals) / len(svals)
            result["numeric"] = {
                "count": len(svals),
                "min": _clean_num(svals[0]),
                "mean": _clean_num(mean_val),
                "p50": _clean_num(percentile(svals, 50)),
                "p95": _clean_num(percentile(svals, 95)),
                "max": _clean_num(svals[-1]),
            }
        if self.value_counts:
            result["top_values"] = [
                {"value": k, "count": v}
                for k, v in self.value_counts.most_common(top_n)
            ]
        return result


def _clean_num(val: float) -> int | float:
    if not math.isfinite(val):
        return 0
    if val.is_integer() and abs(val) < 1e15:
        return int(val)
    return round(val, 3)


def _format_num(val: int | float) -> str:
    if isinstance(val, int):
        return str(val)
    if abs(val) >= 100:
        return f"{val:.1f}"
    if abs(val) >= 1:
        return f"{val:.2f}".rstrip("0").rstrip(".")
    return f"{val:.3g}"


def detect_timestamp_field(
    fields: dict[str, FieldStats],
    records: list[Any],
) -> tuple[str | None, list[datetime]]:
    """Detect the primary timestamp field and return parsed UTC datetimes."""
    ordered_candidates: list[str] = []
    lower_map = {k.lower(): k for k in fields}
    for cand in TIMESTAMP_CANDIDATES:
        if cand in lower_map:
            ordered_candidates.append(lower_map[cand])
    for key in fields:
        low = key.lower()
        if key not in ordered_candidates and (
            low.endswith(("_at", ".timestamp", ".ts", "_time")) or "timestamp" in low
        ):
            ordered_candidates.append(key)

    sample = records[:500]
    best_field: str | None = None
    best_hits = 0

    for cand in ordered_candidates:
        hits = 0
        checked = 0
        for rec in sample:
            flat = flatten_record(rec)
            if cand not in flat:
                continue
            val = flat[cand]
            if val is None:
                continue
            checked += 1
            if parse_timestamp(val) is not None:
                hits += 1
        if checked > 0 and hits >= max(1, int(checked * 0.6)) and hits > best_hits:
            best_hits = hits
            best_field = cand

    if best_field is None:
        return None, []

    timestamps: list[datetime] = []
    for rec in records:
        flat = flatten_record(rec)
        if best_field in flat:
            dt = parse_timestamp(flat[best_field])
            if dt is not None:
                timestamps.append(dt)
    return best_field, timestamps


def detect_level_field(fields: dict[str, FieldStats], total_records: int) -> str | None:
    """Detect a categorical severity/level/status field with reasonable cardinality."""
    if total_records == 0:
        return None
    lower_map = {k.lower(): k for k in fields}
    for cand in LEVEL_CANDIDATES:
        path = lower_map.get(cand)
        if path is None:
            continue
        fs = fields[path]
        if fs.present_count < max(1, int(total_records * 0.3)):
            continue
        unique = len(fs.value_counts)
        if 1 <= unique <= 25:
            return path
    return None


def build_timeline_buckets(
    timestamps: list[datetime],
    *,
    max_buckets: int = 24,
) -> list[dict[str, Any]]:
    """Bucket UTC timestamps evenly for chart visualization."""
    if not timestamps:
        return []
    ordered = sorted(timestamps)
    start = ordered[0]
    end = ordered[-1]
    span = (end - start).total_seconds()
    if span <= 0:
        return [
            {
                "label": start.strftime("%Y-%m-%d %H:%M:%S"),
                "start": start.isoformat(),
                "end": end.isoformat(),
                "count": len(ordered),
            }
        ]

    bucket_count = min(max_buckets, max(6, int(math.sqrt(len(ordered)))))
    step = span / bucket_count
    counts = [0] * bucket_count
    start_ts = start.timestamp()
    for dt in ordered:
        idx = int((dt.timestamp() - start_ts) / step)
        if idx >= bucket_count:
            idx = bucket_count - 1
        counts[idx] += 1

    use_date = span >= 86_400 * 2
    buckets: list[dict[str, Any]] = []
    for i, count in enumerate(counts):
        b_start = datetime.fromtimestamp(start_ts + i * step, tz=timezone.utc)
        b_end = datetime.fromtimestamp(start_ts + (i + 1) * step, tz=timezone.utc)
        label = b_start.strftime("%m-%d %H:%M") if use_date else b_start.strftime("%H:%M:%S")
        buckets.append(
            {
                "label": label,
                "start": b_start.isoformat(),
                "end": b_end.isoformat(),
                "count": count,
            }
        )
    return buckets


def compute_stats(
    loaded: LoadResult,
    *,
    max_depth: int = 4,
    top_n: int = 5,
) -> dict[str, Any]:
    """Compute schema, numeric, categorical, and timeline stats for a LoadResult."""
    fields: dict[str, FieldStats] = {}
    raw_records = [r.data for r in loaded.records]
    total = len(raw_records)

    for rec in raw_records:
        flat = flatten_record(rec, max_depth=max_depth)
        for path, value in flat.items():
            fs = fields.get(path)
            if fs is None:
                fs = FieldStats(path=path)
                fields[path] = fs
            fs.observe(value)

    ts_field, timestamps = detect_timestamp_field(fields, raw_records)
    level_field = detect_level_field(fields, total)

    time_range: dict[str, Any] | None = None
    if timestamps:
        ordered = sorted(timestamps)
        time_range = {
            "field": ts_field,
            "count": len(ordered),
            "min": ordered[0].isoformat(),
            "max": ordered[-1].isoformat(),
            "duration_seconds": round((ordered[-1] - ordered[0]).total_seconds(), 2),
        }

    level_counts: list[dict[str, Any]] = []
    if level_field is not None and level_field in fields:
        level_counts = [
            {"value": k, "count": v}
            for k, v in fields[level_field].value_counts.most_common(25)
        ]

    field_dicts = [
        fs.to_dict(total, top_n=top_n)
        for fs in sorted(fields.values(), key=lambda f: (-f.present_count, f.path))
    ]

    return {
        "source": loaded.source,
        "total_records": total,
        "parse_errors": len(loaded.errors),
        "error_samples": [e.to_dict() for e in loaded.errors[:10]],
        "blank_lines": loaded.blank_lines,
        "truncated": loaded.truncated,
        "field_count": len(field_dicts),
        "timestamp_field": ts_field,
        "time_range": time_range,
        "timeline": build_timeline_buckets(timestamps),
        "level_field": level_field,
        "level_counts": level_counts,
        "fields": field_dicts,
    }


def format_stats_text(summary: dict[str, Any]) -> str:
    """Render computed stats as a crisp, readable terminal report."""
    lines: list[str] = []
    lines.append(f"Source:       {summary['source']}")
    rec_line = f"Records:      {summary['total_records']:,}"
    if summary.get("truncated"):
        rec_line += " (truncated)"
    if summary["parse_errors"]:
        rec_line += f"  |  Parse errors: {summary['parse_errors']:,}"
    lines.append(rec_line)
    lines.append(f"Schema:       {summary['field_count']} fields")

    tr = summary.get("time_range")
    if tr:
        lines.append(
            f"Time range:   {tr['min']}  →  {tr['max']} ({tr['duration_seconds']}s, field: {tr['field']})"
        )

    level_counts = summary.get("level_counts") or []
    if level_counts:
        lf = summary.get("level_field")
        parts = [f"{item['value']}={item['count']}" for item in level_counts[:8]]
        lines.append(f"Breakdown ({lf}): " + "  ".join(parts))

    fields = summary.get("fields") or []
    if fields:
        lines.append("")
        path_w = min(34, max(12, max(len(f["path"]) for f in fields)))
        header = f"{'FIELD':<{path_w}}  {'TYPES':<14}  {'SEEN':>6}  {'UNIQ':>6}  DETAILS"
        lines.append(header)
        lines.append("-" * len(header))
        for f in fields:
            types = "/".join(f["types"].keys())
            if len(types) > 14:
                types = types[:13] + "…"
            pct = f"{f['coverage'] * 100:.0f}%"
            uniq = f"{f['unique']}+" if f["unique_capped"] else str(f["unique"])
            details = _describe_field(f)
            path = f["path"]
            if len(path) > path_w:
                path = path[: path_w - 1] + "…"
            lines.append(f"{path:<{path_w}}  {types:<14}  {pct:>6}  {uniq:>6}  {details}")

    err_samples = summary.get("error_samples") or []
    if err_samples:
        lines.append("")
        lines.append("Parse error samples:")
        for err in err_samples[:5]:
            lines.append(f"  line {err['line_number']}: {err['message']} — {err['raw']}")

    return "\n".join(lines)


def _describe_field(f: dict[str, Any]) -> str:
    parts: list[str] = []
    if f.get("nulls"):
        parts.append(f"nulls={f['nulls']}")
    num = f.get("numeric")
    if num:
        parts.append(
            f"min={_format_num(num['min'])} p50={_format_num(num['p50'])} "
            f"p95={_format_num(num['p95'])} max={_format_num(num['max'])}"
        )
    else:
        top = f.get("top_values") or []
        if top:
            sample = ", ".join(f"{t['value']} ({t['count']})" for t in top[:3])
            if len(sample) > 64:
                sample = sample[:63] + "…"
            parts.append(f"top: {sample}")
    return "  ".join(parts)


def format_stats_json(summary: dict[str, Any]) -> str:
    return json.dumps(summary, indent=2, ensure_ascii=False)
