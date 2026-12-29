"""Human-friendly filtering, sorting, projection, and output formatting."""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from typing import Any

from .parser import MISSING, Record, flatten_record, get_path, is_number, stringify_value

_EXPR_RE = re.compile(
    r"^\s*([A-Za-z0-9_.\-$]+)\s*(>=|<=|!=|!~|==|=|>|<|~)\s*(.*?)\s*$"
)


@dataclass(frozen=True)
class Predicate:
    """Single compiled `--where` filter expression."""

    field: str
    op: str
    raw_value: str
    regex: re.Pattern[str] | None = None


def parse_predicate(expr: str) -> Predicate:
    """Parse a filter expression like 'status>=500', 'msg~timeout', or 'exists:error'."""
    text = expr.strip()
    if text.startswith("exists:"):
        field = text[len("exists:") :].strip()
        if not field:
            raise ValueError(f"Invalid exists filter: {expr!r}")
        return Predicate(field=field, op="exists", raw_value="")
    if text.startswith("missing:"):
        field = text[len("missing:") :].strip()
        if not field:
            raise ValueError(f"Invalid missing filter: {expr!r}")
        return Predicate(field=field, op="missing", raw_value="")

    match = _EXPR_RE.match(text)
    if not match:
        raise ValueError(
            f"Invalid filter expression {expr!r}. "
            "Expected field<op>value (ops: =, !=, >, >=, <, <=, ~, !~) or exists:field / missing:field."
        )
    field, op, raw_val = match.groups()
    if op == "==":
        op = "="
    if len(raw_val) >= 2 and raw_val[0] == raw_val[-1] and raw_val[0] in {"'", '"'}:
        raw_val = raw_val[1:-1]

    compiled = None
    if op in {"~", "!~"}:
        try:
            compiled = re.compile(raw_val, re.IGNORECASE)
        except re.error:
            compiled = re.compile(re.escape(raw_val), re.IGNORECASE)

    return Predicate(field=field, op=op, raw_value=raw_val, regex=compiled)


def _coerce_literal(raw: str) -> Any:
    low = raw.lower()
    if low == "null" or low == "none":
        return None
    if low == "true":
        return True
    if low == "false":
        return False
    try:
        return int(raw)
    except ValueError:
        pass
    try:
        return float(raw)
    except ValueError:
        return raw


def _values_equal(actual: Any, raw_expected: str) -> bool:
    expected = _coerce_literal(raw_expected)
    if actual is None:
        return expected is None
    if isinstance(actual, bool):
        return isinstance(expected, bool) and actual is expected
    if is_number(actual) and is_number(expected):
        return float(actual) == float(expected)
    return str(actual) == raw_expected


def _compare_order(actual: Any, op: str, raw_expected: str) -> bool:
    if actual is MISSING or actual is None:
        return False
    expected = _coerce_literal(raw_expected)
    if is_number(actual) and is_number(expected):
        left: Any = float(actual)
        right: Any = float(expected)
    else:
        left = str(actual)
        right = raw_expected
    if op == ">":
        return left > right
    if op == ">=":
        return left >= right
    if op == "<":
        return left < right
    if op == "<=":
        return left <= right
    return False


def matches_predicate(record_data: Any, pred: Predicate) -> bool:
    """Evaluate a compiled Predicate against a single JSON value."""
    val = get_path(record_data, pred.field)
    if pred.op == "exists":
        return val is not MISSING and val is not None
    if pred.op == "missing":
        return val is MISSING or val is None
    if val is MISSING:
        return pred.op in {"!=", "!~"}
    if pred.op == "=":
        return _values_equal(val, pred.raw_value)
    if pred.op == "!=":
        return not _values_equal(val, pred.raw_value)
    if pred.op in {">", ">=", "<", "<="}:
        return _compare_order(val, pred.op, pred.raw_value)
    if pred.op == "~":
        text = stringify_value(val, max_len=0)
        return pred.regex is not None and pred.regex.search(text) is not None
    if pred.op == "!~":
        text = stringify_value(val, max_len=0)
        return pred.regex is None or pred.regex.search(text) is None
    return False


def filter_and_sort(
    records: list[Record],
    *,
    where: list[str] | None = None,
    grep: str | None = None,
    sort_by: str | None = None,
    limit: int | None = None,
) -> list[Record]:
    """Filter, regex-search, sort, and slice records."""
    predicates = [parse_predicate(expr) for expr in (where or [])]
    grep_re: re.Pattern[str] | None = None
    if grep:
        try:
            grep_re = re.compile(grep, re.IGNORECASE)
        except re.error:
            grep_re = re.compile(re.escape(grep), re.IGNORECASE)

    out: list[Record] = []
    for rec in records:
        if predicates and not all(matches_predicate(rec.data, p) for p in predicates):
            continue
        if grep_re is not None:
            blob = json.dumps(rec.data, ensure_ascii=False, separators=(",", ":"))
            if grep_re.search(blob) is None:
                continue
        out.append(rec)

    if sort_by:
        desc = sort_by.startswith("-")
        field = sort_by[1:] if desc else sort_by
        present: list[tuple[Any, Record]] = []
        missing: list[Record] = []
        for rec in out:
            val = get_path(rec.data, field)
            if val is MISSING or val is None:
                missing.append(rec)
            else:
                present.append((val, rec))

        all_numeric = present and all(is_number(v) for v, _ in present)
        if all_numeric:
            present.sort(key=lambda item: float(item[0]), reverse=desc)
        else:
            present.sort(key=lambda item: stringify_value(item[0], max_len=0), reverse=desc)
        out = [rec for _, rec in present] + missing

    if limit is not None and limit >= 0:
        out = out[:limit]
    return out


def project_record(data: Any, fields: list[str]) -> dict[str, Any]:
    return {
        f: (None if (v := get_path(data, f)) is MISSING else v)
        for f in fields
    }


def _choose_columns(records: list[Record], fields: list[str] | None) -> list[str]:
    if fields:
        return fields
    seen: list[str] = []
    for rec in records[:200]:
        for key in flatten_record(rec.data, max_depth=3).keys():
            if key not in seen:
                seen.append(key)
    return seen[:8]


def format_query_output(
    records: list[Record],
    *,
    fmt: str = "table",
    fields: list[str] | None = None,
    max_col_width: int = 44,
) -> str:
    """Serialize query results to table, jsonl, json, or csv."""
    fmt = fmt.lower()
    if fmt == "jsonl":
        lines = []
        for rec in records:
            obj = project_record(rec.data, fields) if fields else rec.data
            lines.append(json.dumps(obj, ensure_ascii=False))
        return "\n".join(lines)

    if fmt == "json":
        payload = [project_record(rec.data, fields) if fields else rec.data for rec in records]
        return json.dumps(payload, indent=2, ensure_ascii=False)

    cols = _choose_columns(records, fields)
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow(cols)
        for rec in records:
            row = []
            for c in cols:
                val = get_path(rec.data, c)
                row.append("" if val is MISSING else stringify_value(val, max_len=0))
            writer.writerow(row)
        return buf.getvalue().rstrip("\n")

    if not records:
        return "(no matching records)"

    rows: list[list[str]] = []
    for rec in records:
        rows.append(
            [
                stringify_value(get_path(rec.data, c), max_len=max_col_width)
                for c in cols
            ]
        )

    widths = [
        min(max_col_width, max([len(c)] + [len(r[i]) for r in rows]))
        for i, c in enumerate(cols)
    ]
    header = "  ".join(f"{c:<{widths[i]}}" for i, c in enumerate(cols))
    sep = "  ".join("-" * widths[i] for i in range(len(cols)))
    body = [
        "  ".join(f"{r[i]:<{widths[i]}}" for i in range(len(cols)))
        for r in rows
    ]
    return "\n".join([header, sep, *body])
