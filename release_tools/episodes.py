"""Shared episode identifier helpers."""

from collections.abc import Mapping
from pathlib import Path


def is_special(episode: str) -> bool:
    """Return whether an identifier is not an ASCII decimal episode number."""
    return not (episode.isascii() and episode.isdecimal())


def output_dir_for(episode: str, out_dir: str | Path, specials: Mapping[str, object] | None = None) -> Path:
    """Return the configured output folder for an episode or special."""
    root = Path(out_dir)
    if not is_special(episode):
        return root

    key, default = ("nc_folder", "Extras") if episode.upper().startswith("NC") else ("folder", "Specials")
    folder = (specials or {}).get(key, default)
    if not isinstance(folder, str):
        raise ValueError(f"[tool.muxtools.specials] {key} must be a folder name")
    relative = Path(folder)
    target = root / relative
    if relative.is_absolute() or relative.drive or not target.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"[tool.muxtools.specials] {key} must stay inside out_dir")
    return target
