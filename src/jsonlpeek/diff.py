"""Compare two JSONL files for schema drift, metric shifts, and keyed record diffs."""

from __future__ import annotations

import json
from typing import Any

from .parser import MISSING, LoadResult, flatten_record, get_path, hashable_key, stringify_value
from .stats import compute_stats


def diff_jsonl(
    base: LoadResult,
    target: LoadResult,
    *,
    key_field: str | None = None,
    max_examples: int = 20,
) -> dict[str, Any]:
    """Produce a structured diff between two JSONL datasets."""
    stats_a = compute_stats(base)
    stats_b = compute_stats(target)

    fields_a = {f["path"]: f for f in stats_a["fields"]}
    fields_b = {f["path"]: f for f in stats_b["fields"]}

    added_fields = sorted(set(fields_b) - set(fields_a))
    removed_fields = sorted(set(fields_a) - set(fields_b))
    common_fields = sorted(set(fields_a) & set(fields_b))

    type_changes: list[dict[str, Any]] = []
    numeric_deltas: list[dict[str, Any]] = []

    for path in common_fields:
        fa = fields_a[path]
        fb = fields_b[path]
        types_a = sorted(fa["types"].keys())
        types_b = sorted(fb["types"].keys())
        if types_a != types_b:
            type_changes.append({"path": path, "before": types_a, "after": types_b})

        na = fa.get("numeric")
        nb = fb.get("numeric")
        if na and nb:
            mean_delta = nb["mean"] - na["mean"]
            p95_delta = nb["p95"] - na["p95"]
            mean_pct = ((mean_delta / na["mean"]) * 100.0) if na["mean"] else None
            p95_pct = ((p95_delta / na["p95"]) * 100.0) if na["p95"] else None
            numeric_deltas.append(
                {
                    "path": path,
                    "mean_before": na["mean"],
                    "mean_after": nb["mean"],
                    "mean_delta": round(mean_delta, 3),
                    "mean_pct": round(mean_pct, 1) if mean_pct is not None else None,
                    "p95_before": na["p95"],
                    "p95_after": nb["p95"],
                    "p95_delta": round(p95_delta, 3),
                    "p95_pct": round(p95_pct, 1) if p95_pct is not None else None,
                }
            )

    level_delta: dict[str, Any] | None = None
    lf = stats_a.get("level_field") or stats_b.get("level_field")
    if lf:
        map_a = {i["value"]: i["count"] for i in stats_a.get("level_counts", [])} if stats_a.get("level_field") == lf else {}
        map_b = {i["value"]: i["count"] for i in stats_b.get("level_counts", [])} if stats_b.get("level_field") == lf else {}
        if map_a or map_b:
            rows = []
            for label in sorted(set(map_a) | set(map_b)):
                ca = map_a.get(label, 0)
                cb = map_b.get(label, 0)
                rows.append({"value": label, "before": ca, "after": cb, "delta": cb - ca})
            level_delta = {"field": lf, "rows": rows}

    record_diff: dict[str, Any] | None = None
    if key_field:
        record_diff = _diff_by_key(base, target, key_field, max_examples=max_examples)

    return {
        "base": base.source,
        "target": target.source,
        "records": {
            "before": stats_a["total_records"],
            "after": stats_b["total_records"],
            "delta": stats_b["total_records"] - stats_a["total_records"],
        },
        "parse_errors": {
            "before": stats_a["parse_errors"],
            "after": stats_b["parse_errors"],
            "delta": stats_b["parse_errors"] - stats_a["parse_errors"],
        },
        "schema": {
            "added": added_fields,
            "removed": removed_fields,
            "type_changes": type_changes,
        },
        "level_delta": level_delta,
        "numeric_deltas": numeric_deltas,
        "keyed_diff": record_diff,
    }


def _diff_by_key(
    base: LoadResult,
    target: LoadResult,
    key_field: str,
    *,
    max_examples: int = 20,
) -> dict[str, Any]:
    map_a: dict[str, Any] = {}
    map_b: dict[str, Any] = {}
    dup_a = 0
    dup_b = 0

    for rec in base.records:
        raw_k = get_path(rec.data, key_field)
        if raw_k is MISSING:
            continue
        k = hashable_key(raw_k)
        if k in map_a:
            dup_a += 1
        map_a[k] = rec.data

    for rec in target.records:
        raw_k = get_path(rec.data, key_field)
        if raw_k is MISSING:
            continue
        k = hashable_key(raw_k)
        if k in map_b:
            dup_b += 1
        map_b[k] = rec.data

    keys_a = set(map_a)
    keys_b = set(map_b)
    added = sorted(keys_b - keys_a)
    removed = sorted(keys_a - keys_b)
    common = sorted(keys_a & keys_b)

    changed: list[dict[str, Any]] = []
    unchanged = 0
    for k in common:
        fa = flatten_record(map_a[k])
        fb = flatten_record(map_b[k])
        changes: list[dict[str, Any]] = []
        for path in sorted(set(fa) | set(fb)):
            va = fa.get(path, MISSING)
            vb = fb.get(path, MISSING)
            if va is MISSING and vb is MISSING:
                continue
            if va is MISSING or vb is MISSING or va != vb or type(va) is not type(vb):
                changes.append(
                    {
                        "path": path,
                        "before": None if va is MISSING else va,
                        "after": None if vb is MISSING else vb,
                        "status": "added" if va is MISSING else ("removed" if vb is MISSING else "modified"),
                    }
                )
        if changes:
            changed.append({"key": k, "changes": changes})
        else:
            unchanged += 1

    return {
        "key_field": key_field,
        "added_count": len(added),
        "removed_count": len(removed),
        "changed_count": len(changed),
        "unchanged_count": unchanged,
        "duplicate_keys": {"before": dup_a, "after": dup_b},
        "added_keys": added[:max_examples],
        "removed_keys": removed[:max_examples],
        "changed": changed[:max_examples],
    }


def _signed(val: int | float) -> str:
    return f"+{val}" if val > 0 else str(val)


def format_diff_text(diff: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"Base:     {diff['base']}")
    lines.append(f"Target:   {diff['target']}")
    r = diff["records"]
    lines.append(f"Records:  {r['before']:,} → {r['after']:,} ({_signed(r['delta'])})")
    pe = diff["parse_errors"]
    if pe["before"] or pe["after"]:
        lines.append(f"Errors:   {pe['before']:,} → {pe['after']:,} ({_signed(pe['delta'])})")

    schema = diff["schema"]
    if schema["added"] or schema["removed"] or schema["type_changes"]:
        lines.append("")
        lines.append("Schema changes:")
        for f in schema["added"]:
            lines.append(f"  + {f}")
        for f in schema["removed"]:
            lines.append(f"  - {f}")
        for tc in schema["type_changes"]:
            lines.append(f"  ~ {tc['path']}: {'/'.join(tc['before'])} → {'/'.join(tc['after'])}")

    ld = diff.get("level_delta")
    if ld:
        lines.append("")
        lines.append(f"Breakdown ({ld['field']}):")
        for row in ld["rows"]:
            lines.append(
                f"  {row['value']:<16} {row['before']:>5} → {row['after']:<5} ({_signed(row['delta'])})"
            )

    nd = diff.get("numeric_deltas") or []
    if nd:
        lines.append("")
        lines.append("Numeric deltas (mean / p95):")
        for item in nd:
            mp = f" ({_signed(item['mean_pct'])}%)" if item["mean_pct"] is not None else ""
            pp = f" ({_signed(item['p95_pct'])}%)" if item["p95_pct"] is not None else ""
            lines.append(
                f"  {item['path']:<24} mean {item['mean_before']} → {item['mean_after']}{mp}"
                f"  |  p95 {item['p95_before']} → {item['p95_after']}{pp}"
            )

    kd = diff.get("keyed_diff")
    if kd:
        lines.append("")
        lines.append(
            f"Record diff (key={kd['key_field']}): "
            f"+{kd['added_count']} added  -{kd['removed_count']} removed  "
            f"~{kd['changed_count']} changed  ={kd['unchanged_count']} unchanged"
        )
        if kd["duplicate_keys"]["before"] or kd["duplicate_keys"]["after"]:
            lines.append(
                f"  note: duplicate keys skipped (base={kd['duplicate_keys']['before']}, "
                f"target={kd['duplicate_keys']['after']})"
            )
        for k in kd["added_keys"]:
            lines.append(f"  + {k}")
        for k in kd["removed_keys"]:
            lines.append(f"  - {k}")
        for entry in kd["changed"]:
            lines.append(f"  ~ {entry['key']}:")
            for ch in entry["changes"][:8]:
                b = stringify_value(ch["before"], max_len=40)
                a = stringify_value(ch["after"], max_len=40)
                if ch["status"] == "added":
                    lines.append(f"      + {ch['path']}: {a}")
                elif ch["status"] == "removed":
                    lines.append(f"      - {ch['path']}: {b}")
                else:
                    lines.append(f"      ~ {ch['path']}: {b} → {a}")

    if (
        not schema["added"]
        and not schema["removed"]
        and not schema["type_changes"]
        and not ld
        and not nd
        and not kd
        and r["delta"] == 0
    ):
        lines.append("")
        lines.append("No structural or metric differences detected.")

    return "\n".join(lines)


def format_diff_json(diff: dict[str, Any]) -> str:
    return json.dumps(diff, indent=2, ensure_ascii=False)
