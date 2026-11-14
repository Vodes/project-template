"""Render upload titles from project settings and episode context."""

import re
from collections.abc import Mapping
from typing import Any

_TOKEN = re.compile(r"\$([^$\r\n]+)\$")


def render_title(template: str, mux_config: Mapping[str, Any], episode: str | None = None) -> str:
    """Expand settings and an already-normalized episode identifier in a title."""
    if not isinstance(template, str) or not template.strip():
        raise ValueError("Upload title template must be a non-empty string.")

    def replace(match: re.Match[str]) -> str:
        name = match.group(1)
        token = match.group(0)
        if name == "ep":
            if episode is None:
                raise ValueError("Upload title token $ep$ is unavailable without an episode.")
            return episode
        value = mux_config.get("show_name" if name == "show" else name)
        if not isinstance(value, str):
            raise ValueError(f"Upload title token {token} is unknown or is not a string setting.")
        if _TOKEN.search(value):
            raise ValueError(f"Upload title setting {name!r} contains another token; put tokens directly in the upload title.")
        return value

    title = _TOKEN.sub(replace, template)
    if not title.strip():
        raise ValueError("Upload title must not be empty.")
    return title
