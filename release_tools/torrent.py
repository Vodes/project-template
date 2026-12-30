"""Create torrent files with torf."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from rich.progress import Progress
from torf import Torrent


def torrent_path(source: Path, torrent_dir: Path) -> Path:
    """Return where the torrent for a file or folder is stored."""
    return torrent_dir.resolve() / f"{source.resolve().name}.torrent"


def new_torrent_path(source: Path, torrent_dir: Path) -> Path:
    """Return the path for a new torrent, rejecting an existing file."""
    destination = torrent_path(source, torrent_dir)
    if destination.exists():
        raise FileExistsError(f"Torrent already exists: {destination}")
    return destination


def create_torrent(source: Path, torrent_dir: Path, trackers: Sequence[str]) -> Path:
    """Hash a muxed file or a whole folder and return the resulting .torrent path.

    A folder's contents are displayed before hashing so the user can see the batch payload.
    """
    source = source.resolve()
    if not source.exists():
        raise FileNotFoundError(f"Torrent input does not exist: {source}")
    destination = new_torrent_path(source, torrent_dir)
    if destination.is_relative_to(source):
        raise ValueError("The torrent directory must be outside the batch output folder.")

    torrent = Torrent(path=str(source), trackers=list(trackers))
    if source.is_dir():
        files: list[Path] = []
        for path in source.rglob("*"):
            if path.is_symlink() or path.is_junction():
                raise ValueError(f"Batch folders cannot contain symbolic links or junctions: {path}")
            if path.is_file():
                files.append(path)
        files.sort()
        if not any(path.stat().st_size for path in files):
            raise ValueError(f"Batch folder has no non-empty files: {source}")

        # torf filters hidden files by default; its public metainfo can include the whole folder.
        info = torrent.metainfo["info"]
        info["name"] = source.name
        info["files"] = [{"length": path.stat().st_size, "path": list(path.relative_to(source).parts)} for path in files]
        torrent.piece_size = None
        print(f"Batch contents in {source}:")
        for path in files:
            print(f"  {path.relative_to(source)}")

    with Progress() as progress:
        task = progress.add_task(f"Hashing {source.name}", total=None)

        def update(_torrent: Any, _filepath: str, pieces_done: int, pieces_total: int) -> None:
            progress.update(task, completed=pieces_done, total=pieces_total)

        if not torrent.generate(callback=update, interval=0.5):
            raise RuntimeError(f"Hashing was interrupted: {source}")

    destination.parent.mkdir(parents=True, exist_ok=True)
    torrent.write(str(destination))
    print(f"Created torrent: {destination}")
    return destination
