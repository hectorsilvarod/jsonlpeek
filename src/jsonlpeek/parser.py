"""Streaming JSONL/NDJSON parser and nested-path helpers."""

from __future__ import annotations

import gzip
import io
import json
import re
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, TextIO

MISSING = object()


@dataclass(frozen=True)
class ParseError:
    """Represents a malformed JSON line encountered while reading."""

    line_number: int
    raw: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "line_number": self.line_number,
            "raw": self.raw,
            "message": self.message,
        }


@dataclass(frozen=True)
class Record:
    """A successfully parsed JSONL record with its 1-based line number."""

    line_number: int
    data: Any


@dataclass
class LoadResult:
    """Collection of parsed records and parse errors from a source."""

    source: str
    records: list[Record]
    errors: list[ParseError]
    blank_lines: int = 0
    truncated: bool = False


def _is_gzip_file(path: Path) -> bool:
    if path.suffix.lower() in {".gz", ".gzip"}:
        return True
    try:
        with path.open("rb") as fh:
            return fh.read(2) == b"\x1f\x8b"
    except OSError:
        return False


@contextmanager
def open_source(source: str) -> Iterator[TextIO]:
    """Open a file path (plain or gzip) or stdin when source is '-'."""
    if source == "-":
        yield sys.stdin
        return

    path = Path(source)
    if not path.exists():
        raise FileNotFoundError(f"Input file not found: {source}")
    if _is_gzip_file(path):
        with gzip.open(path, "rt", encoding="utf-8-sig", errors="replace") as fh:
            yield fh
    else:
        with path.open("rt", encoding="utf-8-sig", errors="replace") as fh:
            yield fh


def iter_jsonl(
    stream: TextIO,
    *,
    strict: bool = False,
) -> Iterator[Record | ParseError]:
    """Yield Record or ParseError objects from a text stream line by line."""
    for line_number, raw_line in enumerate(stream, start=1):
        stripped = raw_line.strip()
        if line_number == 1:
            stripped = stripped.removeprefix("\ufeff").strip()
        if not stripped:
            continue
        try:
            value = json.loads(stripped)
        except json.JSONDecodeError as exc:
            snippet = stripped if len(stripped) <= 200 else stripped[:197] + "..."
            err = ParseError(
                line_number=line_number,
                raw=snippet,
                message=exc.msg,
            )
            if strict:
                raise ValueError(f"Line {line_number}: invalid JSON ({exc.msg})") from exc
            yield err
            continue
        yield Record(line_number=line_number, data=value)


def load_jsonl(
    source: str,
    *,
    strict: bool = False,
    max_records: int | None = None,
) -> LoadResult:
    """Load JSONL records and errors from a path or stdin ('-')."""
    records: list[Record] = []
    errors: list[ParseError] = []
    blank_lines = 0
    truncated = False

    with open_source(source) as stream:
        for line_number, raw_line in enumerate(stream, start=1):
            stripped = raw_line.strip()
            if line_number == 1:
                stripped = stripped.removeprefix("\ufeff").strip()
            if not stripped:
                blank_lines += 1
                continue
            try:
                value = json.loads(stripped)
            except json.JSONDecodeError as exc:
                snippet = stripped if len(stripped) <= 200 else stripped[:197] + "..."
                if strict:
                    raise ValueError(f"Line {line_number}: invalid JSON ({exc.msg})") from exc
                errors.append(ParseError(line_number=line_number, raw=snippet, message=exc.msg))
                continue

            if max_records is not None and len(records) >= max_records:
                truncated = True
                break
            records.append(Record(line_number=line_number, data=value))

    return LoadResult(
        source=source,
        records=records,
        errors=errors,
        blank_lines=blank_lines,
        truncated=truncated,
    )


def json_type_name(value: Any) -> str:
    """Return canonical JSON type name for a Python value."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, str):
        return "str"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return type(value).__name__


def is_number(value: Any) -> bool:
    """Return True for int/float excluding booleans."""
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def get_path(obj: Any, path: str) -> Any:
    """Resolve a dot-separated path against nested dicts/lists, or return MISSING."""
    if path == "$":
        return obj
    if isinstance(obj, dict) and path in obj:
        return obj[path]

    current: Any = obj
    for part in path.split("."):
        if isinstance(current, dict):
            if part in current:
                current = current[part]
            else:
                return MISSING
        elif isinstance(current, list):
            if part.isdigit():
                idx = int(part)
                if 0 <= idx < len(current):
                    current = current[idx]
                else:
                    return MISSING
            else:
                return MISSING
        else:
            return MISSING
    return current


def flatten_record(obj: Any, *, max_depth: int = 4, prefix: str = "") -> dict[str, Any]:
    """Flatten nested JSON objects into dot-separated key paths.

    Arrays and scalars are kept as leaf values so schema reports stay readable.
    Non-dict roots are stored under '$'.
    """
    out: dict[str, Any] = {}
    if not isinstance(obj, dict):
        out[prefix or "$"] = obj
        return out

    if not obj:
        if prefix:
            out[prefix] = obj
        return out

    for key, value in obj.items():
        full_key = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, dict) and value and max_depth > 1:
            out.update(flatten_record(value, max_depth=max_depth - 1, prefix=full_key))
        else:
            out[full_key] = value
    return out


def parse_timestamp(value: Any) -> datetime | None:
    """Parse ISO-8601 strings or Unix timestamps (seconds or milliseconds) to UTC datetime."""
    if isinstance(value, str):
        text = value.strip()
        if not text or len(text) < 10:
            return None
        # Normalize trailing Z for Python 3.9/3.10 fromisoformat compatibility.
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        # Require a date separator to avoid treating random strings as dates.
        if "-" not in text[:10]:
            return None
        # Python 3.9/3.10 only accept 3 or 6 fractional digits.
        text = re.sub(
            r"^(\d{4}-\d{2}-\d{2}[Tt ]\d{2}:\d{2}:\d{2})[.,](\d+)",
            lambda m: m.group(1) + "." + m.group(2)[:6].ljust(6, "0"),
            text,
        )
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            return None
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

    if is_number(value):
        num = float(value)
        # Reasonable UTC epoch bounds: 2000-01-01 to 2100-01-01
        if 946_684_800 <= num <= 4_102_444_800:
            return datetime.fromtimestamp(num, tz=timezone.utc)
        if 946_684_800_000 <= num <= 4_102_444_800_000:
            return datetime.fromtimestamp(num / 1000.0, tz=timezone.utc)

    return None


def stringify_value(value: Any, *, max_len: int = 120) -> str:
    """Format a JSON value concisely for terminal display."""
    if value is MISSING:
        return ""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    else:
        text = str(value)
    text = text.replace("\r", "\\r").replace("\n", "\\n")
    if max_len > 0 and len(text) > max_len:
        return text[: max_len - 1] + "…"
    return text


def hashable_key(value: Any) -> str:
    """Return a canonical string key suitable for counting arbitrary JSON values."""
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def load_jsonl_text(text: str, source: str = "<string>", *, strict: bool = False) -> LoadResult:
    """Convenience helper for parsing JSONL from an in-memory string."""
    records: list[Record] = []
    errors: list[ParseError] = []
    blank_lines = 0
    for item in iter_jsonl(io.StringIO(text), strict=strict):
        if isinstance(item, ParseError):
            errors.append(item)
        else:
            records.append(item)
    return LoadResult(source=source, records=records, errors=errors, blank_lines=blank_lines)
