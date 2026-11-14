"""Find required files for mux scripts."""

from pathlib import Path

from muxtools import GlobSearch


def find_files(pattern: str, *, dir: str | Path = ".", required: bool = True) -> list[Path]:
    """Return matching files in path order; raise if required and none match."""
    matches = sorted(
        (path for path in GlobSearch(pattern, allow_multiple=True, dir=dir, recursive=False).paths if path.is_file()),
        key=lambda path: (str(path).casefold(), str(path)),
    )
    if required and not matches:
        raise FileNotFoundError(f"No files found in {dir} matching {pattern!r}.")
    return matches


def find_file(pattern: str, *, dir: str | Path = ".") -> Path:
    """Return the only matching file; raise if none or multiple files match."""
    matches = find_files(pattern, dir=dir)
    if len(matches) > 1:
        paths = "\n".join(f"  {path}" for path in matches)
        raise ValueError(f"More than one file in {dir} matches {pattern!r}:\n{paths}")
    return matches[0]
