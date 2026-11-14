"""Read environment values with an optional dotenv file as a fallback."""

from __future__ import annotations

import os
import re
from pathlib import Path


_ASSIGNMENT = re.compile(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)(?:\s*=(.*)|\s*(?:#.*)?)$")
_QUOTED = {
    "'": re.compile(r"'((?:\\.|[^'\\])*)'\s*(?:#.*)?"),
    '"': re.compile(r'"((?:\\.|[^"\\])*)"\s*(?:#.*)?'),
}
_ESCAPES = {"\\": "\\", '"': '"', "n": "\n", "r": "\r", "t": "\t", "a": "\a", "b": "\b", "f": "\f", "v": "\v"}


def _invalid(path: Path, line: int) -> ValueError:
    return ValueError(f"Invalid .env syntax at {path}:{line}")


def _value(raw: str, path: Path, line: int) -> str:
    stripped = raw.lstrip()
    if not stripped.startswith(("'", '"')):
        return re.sub(r"\s+#.*$", "", raw).strip()

    quote = stripped[0]
    match = _QUOTED[quote].fullmatch(stripped)
    if not match:
        raise _invalid(path, line)
    escapes = {"\\": "\\", "'": "'"} if quote == "'" else _ESCAPES
    return re.sub(r"\\(.)", lambda escaped: escapes.get(escaped[1], escaped[0]), match[1])


def get_env_attr(name: str, default: str | None = None, *, env_file: str | Path = ".env") -> str | None:
    """Return an inherited value or read it from a dotenv file without changing the environment."""
    if name in os.environ:
        return os.environ[name]
    path = Path(env_file)
    try:
        content = path.read_bytes()
    except FileNotFoundError:
        return default
    try:
        lines = content.decode("utf-8-sig").split("\n")
    except UnicodeDecodeError as exc:
        raise _invalid(path, content[: exc.start].count(b"\n") + 1) from None

    value: str | None = None
    for line_number, line in enumerate(lines, 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = _ASSIGNMENT.fullmatch(line)
        if match is None:
            raise _invalid(path, line_number)
        key, raw = match.groups()
        parsed = _value(raw, path, line_number) if raw is not None else None
        if key == name:
            value = parsed
    return default if value is None else value
