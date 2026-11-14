"""Helpers for selecting subtitles from source files."""

from pathlib import Path
from typing import Any

from muxtools import GlobSearch, ParsedFile, SubFile, TrackType


def extract_subtitle(
    source: str | Path | GlobSearch,
    *,
    lang: str | None = None,
    name: str | None = None,
    match_index: int | None = None,
    use_regex: bool = True,
    preserve_delay: bool = False,
    quiet: bool = True,
    **kwargs: Any,
) -> SubFile:
    """Extract an editable subtitle selected by language and/or track name.

    Exactly one matching subtitle is required unless ``match_index`` selects
    a zero-based position among the filtered matches. ``name`` is matched as
    a regex by default. Extra keyword arguments are passed to ``SubFile.from_mkv``.
    """
    if isinstance(source, GlobSearch):
        if not source.paths:
            raise FileNotFoundError("The source GlobSearch did not match any files.")
        if len(source.paths) > 1:
            paths = "\n".join(f"  {path}" for path in source.paths)
            raise ValueError(f"The source GlobSearch matched more than one path:\n{paths}")
        source = source.paths[0]

    parsed = ParsedFile.from_file(source)
    matches = parsed.find_tracks(type=TrackType.SUB, lang=lang, name=name, use_regex=use_regex)
    if not matches:
        raise ValueError(f"No subtitle tracks in {parsed.source} match language {lang!r} and name {name!r}.")

    if match_index is None:
        if len(matches) != 1:
            options = "\n".join(f"  {index}: language={track.language!r}, title={track.title!r}" for index, track in enumerate(matches))
            raise ValueError(
                f"Multiple subtitle tracks in {parsed.source} match language {lang!r} and name {name!r}:\n{options}\n"
                "Provide a more specific lang or name, or choose a zero-based match_index."
            )
        match_index = 0
    elif match_index < 0 or match_index >= len(matches):
        raise ValueError(f"Subtitle match_index {match_index} is out of range for {len(matches)} matching track(s) in {parsed.source}.")

    return SubFile.from_mkv(parsed.source, matches[match_index].relative_index, preserve_delay=preserve_delay, quiet=quiet, **kwargs)
