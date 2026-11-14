"""Find releases and create torrent files with torf."""

from __future__ import annotations

import glob
from pathlib import Path
from typing import Any, Sequence

from rich.progress import Progress
from torf import Torrent

from .files import find_file


def _episode_pattern(episode: str, output_glob: str) -> str:
    if "$ep$" not in output_glob:
        raise ValueError("The output glob must contain $ep$ so an episode can be identified.")
    if Path(output_glob).name != output_glob or "/" in output_glob or "\\" in output_glob:
        raise ValueError("The output glob must be a filename pattern, not a path.")
    if not episode or episode in {".", ".."} or "/" in episode or "\\" in episode:
        raise ValueError(f"Invalid episode identifier: {episode!r}")
    return output_glob.replace("$ep$", glob.escape(episode))


def find_episode_output(episode: str, out_dir: Path | str, output_glob: str) -> Path:
    """Find exactly one finished mux for an episode using the configured filename glob."""
    return find_file(_episode_pattern(episode, output_glob), dir=out_dir)


def find_episode_torrent(episode: str, torrent_dir: Path | str, output_glob: str) -> Path:
    """Find a torrent previously created for an episode, even if its mux has moved."""
    return find_file(_episode_pattern(episode, output_glob) + ".torrent", dir=torrent_dir)


def check_torrent_destination(source: Path | str, torrent_dir: Path | str, *, overwrite: bool = False) -> Path:
    """Return the torrent path, rejecting an existing file unless overwriting."""
    destination = Path(torrent_dir).resolve() / f"{Path(source).resolve().name}.torrent"
    if destination.exists() and not overwrite:
        raise FileExistsError(f"Torrent already exists: {destination}")
    return destination


def create_torrent(
    source: Path | str,
    torrent_dir: Path | str,
    trackers: Sequence[str],
    *,
    comment: str | None = None,
    piece_size: int | None = None,
    overwrite: bool = False,
) -> Path:
    """Hash a muxed file or a whole folder and return the resulting .torrent path.

    Torrent files are named after the input, with '.torrent' appended. A folder's
    contents are displayed before hashing so the user can see the batch payload.
    """
    source = Path(source).resolve()
    torrent_dir = Path(torrent_dir).resolve()
    if not source.is_file() and not source.is_dir():
        raise FileNotFoundError(f"Torrent input does not exist: {source}")
    if source.is_dir() and torrent_dir.is_relative_to(source):
        raise ValueError("The torrent directory must be outside the batch output folder.")

    destination = check_torrent_destination(source, torrent_dir, overwrite=overwrite)

    files: list[Path] = []
    if source.is_dir():
        for path in source.rglob("*"):
            if path.is_symlink() or path.is_junction():
                raise ValueError(f"Batch folders cannot contain symbolic links or junctions: {path}")
            if path.is_file():
                files.append(path)
        files.sort()
        if not files or not any(path.stat().st_size for path in files):
            raise ValueError(f"Batch folder has no non-empty files: {source}")

    torrent = Torrent(path=str(source), trackers=list(trackers), comment=comment, piece_size=piece_size)
    if source.is_dir():
        # torf filters hidden files by default; its public metainfo can include the whole folder.
        info = torrent.metainfo["info"]
        info["name"] = source.name
        info["files"] = [{"length": path.stat().st_size, "path": list(path.relative_to(source).parts)} for path in files]
        if piece_size is None:
            torrent.piece_size = None
        print(f"Batch contents in {source}:")
        for path in files:
            print(f"  {path.relative_to(source)}")
    torrent_dir.mkdir(parents=True, exist_ok=True)

    with Progress() as progress:
        task = progress.add_task(f"Hashing {source.name}", total=None)

        def update(_torrent: Any, _filepath: str, pieces_done: int, pieces_total: int) -> None:
            progress.update(task, completed=pieces_done, total=pieces_total)

        if not torrent.generate(callback=update, interval=0.5):
            raise RuntimeError(f"Hashing was interrupted: {source}")

    torrent.write(str(destination), overwrite=overwrite)
    print(f"Created torrent: {destination}")
    return destination
