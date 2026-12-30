"""Expand $tokens$ in configured names, file patterns, and upload titles."""

import re
from collections.abc import Mapping
from glob import escape
from typing import Any

_TOKEN = re.compile(r"\$([^$\r\n]+)\$")
_NOT_IN_FILENAMES = str.maketrans("", "", '<>:"/\\|?*')


def _token_value(name: str, settings: Mapping[str, Any], episode: str | None) -> str | None:
    if name == "ep":
        return episode
    value = settings.get("show_name" if name == "show" else name)
    return value if isinstance(value, str) and not _TOKEN.search(value) else None


def render_title(template: str, settings: Mapping[str, Any], episode: str | None = None, *, label: str = "upload title") -> str:
    """Expand an upload title or other name; raise if a token has no value."""
    if not isinstance(template, str) or not template.strip():
        raise ValueError(f"The {label} must be a non-empty string.")

    def replace(match: re.Match[str]) -> str:
        value = _token_value(match[1], settings, episode)
        if value is None:
            raise ValueError(
                f"Cannot use {match[0]} in {label} {template!r}. Use $show$, $ep$ (single episodes only), or a plain text setting from [muxtools]."
            )
        return value

    return _TOKEN.sub(replace, template)


def _filename_safe(settings: Mapping[str, Any]) -> dict[str, Any]:
    return {key: value.translate(_NOT_IN_FILENAMES) if isinstance(value, str) else value for key, value in settings.items()}


def expand_out_dir(settings: Mapping[str, Any]) -> str:
    """Expand out_dir, dropping characters from token values that folder names cannot contain."""
    return render_title(settings["out_dir"], _filename_safe(settings), label="out_dir")


def expand_out_name(out_name: str, settings: Mapping[str, Any]) -> str:
    """Expand setting tokens in out_name the same way, leaving $ep$, $crc32$ and media tokens for muxtools."""
    safe = _filename_safe(settings)

    def replace(match: re.Match[str]) -> str:
        value = _token_value(match[1], safe, None)
        return match[0] if value is None else value

    return _TOKEN.sub(replace, out_name)


def expand_glob(pattern: str, settings: Mapping[str, Any], episode: str) -> str:
    """Expand known tokens in a glob, matching their values literally."""

    def replace(match: re.Match[str]) -> str:
        value = _token_value(match[1], settings, episode)
        return match[0] if value is None else escape(value)

    return _TOKEN.sub(replace, pattern)


def output_glob(settings: Mapping[str, Any], episode: str) -> str:
    """Return a glob for an episode's mux, with a wildcard for the CRC and other tokens only muxtools can fill."""
    out_name = settings["out_name"]
    if "$ep$" not in out_name:
        raise ValueError(f"out_name must contain $ep$ so episodes can be told apart: {out_name!r}")
    pattern = ""
    # Splitting on the capture group alternates literal text and token names.
    for index, part in enumerate(_TOKEN.split(out_name.removesuffix(".mkv"))):
        value = _token_value(part, settings, episode) if index % 2 else part
        pattern += "*" if value is None else escape(value)
    return f"{pattern}.mkv"
