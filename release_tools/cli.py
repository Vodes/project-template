"""Mux episodes, create torrents, and release your project."""

from __future__ import annotations

import os
import sys
import tomllib
from collections.abc import Callable
from importlib import import_module
from pathlib import Path
from typing import Any

from cyclopts import App, Parameter
from muxtools.config import load_config
from torf import TorfError

from .episodes import episode_settings, is_special, select_episodes
from .files import find_file
from .names import expand_out_dir, output_glob, render_title
from .torrent import create_torrent, new_torrent_path, torrent_path
from .upload import check_site, upload_torrent

# Prefer the project the command is run from; otherwise use the one containing this package.
ROOT = next(
    (path for path in (Path.cwd(), *Path.cwd().parents) if (path / "muxtools.toml").is_file()),
    Path(__file__).resolve().parent.parent,
)


def settings() -> tuple[dict[str, Any], dict[str, Any]]:
    """Return the [muxtools] and [template] settings."""
    path = ROOT / "muxtools.toml"
    try:
        project = load_config(path).settings.model_dump()
        template = tomllib.loads(path.read_text(encoding="utf-8")).get("template")
    except (OSError, ValueError) as exc:
        raise ValueError(f"Cannot load {path}: {exc}") from exc
    if not isinstance(template, dict):
        raise ValueError(f"No [template] section in {path}.")
    # muxtools silently drops tokens for settings that aren't strings.
    if not isinstance(project.get("season", ""), str):
        raise ValueError('season must be quoted in muxtools.toml, for example season = "01".')
    project["out_dir"] = expand_out_dir(project)
    return project, template


def selected_sites(config: dict[str, Any], sites: list[str] | None) -> list[str]:
    selected = sites or config.get("upload_sites", [])
    if not selected:
        raise ValueError("No upload sites selected. Set upload_sites in muxtools.toml or pass --site.")
    if len(set(selected)) != len(selected):
        raise ValueError("An upload site was specified more than once.")
    for site in selected:
        check_site(site, config.get(site, {}), env_file=ROOT / ".env")
    return selected


def _episode_title(episode: str, project: dict[str, Any], config: dict[str, Any]) -> str:
    return render_title(config["special_title" if is_special(episode) else "episode_title"], project, episode)


def _reject_episodes(episodes: list[str] | None) -> None:
    if episodes:
        raise ValueError("--batch uses the whole output folder and cannot be combined with episodes.")


def _mux(episode: str) -> Path:
    print(f"Muxing {episode}...", flush=True)
    output = import_module("mux").mux_episode(episode)
    print(f"Created {output}", flush=True)
    return output


def _publish(path: Path, title: str, sites: list[str], config: dict[str, Any]) -> None:
    for site in sites:
        print(f"Uploading {path.name} to {site}...", flush=True)
        url = upload_torrent(path, site, config.get(site, {}), title=title, env_file=ROOT / ".env")
        print(f"Uploaded to {site}: {url}", flush=True)


def mux(episodes: list[str]) -> None:
    """Mux episodes. Use '*' for all episodes."""
    project, _ = settings()
    for episode in select_episodes(episodes, project, ROOT):
        _mux(episode)


def torrent(episodes: list[str] | None = None, *, batch: bool = False) -> None:
    """Create a torrent for each muxed episode. Use '*' for all episodes.

    Parameters
    ----------
    batch
        Create one torrent of the whole output folder instead.
    """
    project, config = settings()
    torrent_dir = ROOT / config["torrent_dir"]
    if batch:
        _reject_episodes(episodes)
        sources = [ROOT / project["out_dir"]]
    else:
        sources = []
        for episode in select_episodes(episodes, project, ROOT):
            resolved = episode_settings(episode, project)
            sources.append(find_file(output_glob(resolved, episode), dir=ROOT / resolved["out_dir"]))
    for source in sources:
        new_torrent_path(source, torrent_dir)
    for source in sources:
        create_torrent(source, torrent_dir, config["trackers"])


def upload(episodes: list[str] | None = None, *, batch: bool = False, site: list[str] | None = None) -> None:
    """Upload the existing torrent of each episode. Use '*' for all episodes.

    Parameters
    ----------
    batch
        Upload the torrent of the whole output folder instead.
    site
        Upload to this site instead of the configured ones. Can be repeated.
    """
    project, config = settings()
    torrent_dir = ROOT / config["torrent_dir"]
    if batch:
        _reject_episodes(episodes)
        path = torrent_path(ROOT / project["out_dir"], torrent_dir)
        if not path.is_file():
            raise FileNotFoundError(f"Batch torrent does not exist: {path}")
        uploads = [(path, render_title(config["batch_title"], project))]
    else:
        uploads = []
        for episode in select_episodes(episodes, project, ROOT, require_video=False):
            path = find_file(output_glob(episode_settings(episode, project), episode) + ".torrent", dir=torrent_dir)
            uploads.append((path, _episode_title(episode, project, config)))
    sites = selected_sites(config, site)
    for path, title in uploads:
        _publish(path, title, sites, config)


def release(episodes: list[str] | None = None, *, batch: bool = False, site: list[str] | None = None) -> None:
    """Mux, torrent, and upload each episode. Use '*' for all episodes.

    Parameters
    ----------
    batch
        Mux all episodes, then upload the whole output folder as one torrent.
    site
        Upload to this site instead of the configured ones. Can be repeated.
    """
    project, config = settings()
    torrent_dir = ROOT / config["torrent_dir"]
    if batch:
        _reject_episodes(episodes)
        episodes = ["*"]
    chosen = select_episodes(episodes, project, ROOT)
    sites = selected_sites(config, site)

    if batch:
        out_dir = ROOT / project["out_dir"]
        title = render_title(config["batch_title"], project)
        new_torrent_path(out_dir, torrent_dir)
        for episode in chosen:
            _mux(episode)
        _publish(create_torrent(out_dir, torrent_dir, config["trackers"]), title, sites, config)
        return

    titles = [_episode_title(episode, project, config) for episode in chosen]
    for episode, title in zip(chosen, titles):
        _publish(create_torrent(_mux(episode), torrent_dir, config["trackers"]), title, sites, config)


def _run(command: Callable[..., None]) -> None:
    os.chdir(ROOT)
    sys.path.insert(0, str(ROOT))
    try:
        App(name=command.__name__, default_command=command, version_flags=(), default_parameter=Parameter(negative=()))()
    except (ValueError, OSError, RuntimeError, TorfError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


def mux_main() -> None:
    _run(mux)


def torrent_main() -> None:
    _run(torrent)


def upload_main() -> None:
    _run(upload)


def release_main() -> None:
    _run(release)
