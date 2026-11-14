"""Mux episodes, create torrents, and release your project."""

from __future__ import annotations

import importlib.util
import os
import sys
import tomllib
from fnmatch import fnmatchcase
from functools import cache
from glob import escape
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

from cyclopts import App
from muxtools.config import discover_config
from torf import TorfError, Torrent

from .env import get_env_attr
from .episodes import is_special, output_dir_for
from .files import find_files
from .titles import render_title
from .torrent import check_torrent_destination, create_torrent, find_episode_output, find_episode_torrent
from .upload import upload_torrent


def _project_root() -> Path:
    package_root = Path(__file__).resolve().parent.parent
    for directory in (Path.cwd(), *Path.cwd().parents):
        if (directory / "muxtools.toml").is_file():
            return directory
        pyproject = directory / "pyproject.toml"
        if pyproject.is_file():
            try:
                with pyproject.open("rb") as file:
                    tool = tomllib.load(file).get("tool", {})
            except (OSError, tomllib.TOMLDecodeError):
                return directory
            if isinstance(tool, dict) and "muxtools" in tool:
                return directory
    return package_root


ROOT = _project_root()


def _version() -> str:
    path = ROOT / "pyproject.toml"
    try:
        with path.open("rb") as file:
            project = tomllib.load(file).get("project")
    except (OSError, ValueError) as exc:
        raise ValueError(f"Cannot read project version from {path}: {exc}") from exc
    if not isinstance(project, dict) or "version" not in project:
        raise ValueError(f"Cannot read project version from {path}: missing [project] version.")
    return str(project["version"])


app = App(help="Mux episodes and prepare or upload releases. Use '*' for all episodes.", version=_version)


@cache
def _mux_episode_function() -> Callable[[str], Path]:
    name = f"_fansub_project_mux_{uuid4().hex}"
    spec = importlib.util.spec_from_file_location(name, ROOT / "mux.py")
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {ROOT / 'mux.py'}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        del sys.modules[name]
        raise
    return module.mux_episode


def mux_episode(episode: str) -> Path:
    return _mux_episode_function()(episode)


def settings() -> tuple[dict[str, Any], dict[str, Any]]:
    path = ROOT / "muxtools.toml"
    document = None
    if path.is_file():
        try:
            with path.open("rb") as file:
                document = tomllib.load(file)
        except (OSError, ValueError) as exc:
            raise ValueError(f"Cannot load project configuration {path}: {exc}") from exc
        if "muxtools" not in document:
            raise ValueError(f"No [muxtools] section in {path}.")
    try:
        project = discover_config(start=ROOT)
    except (OSError, TypeError, ValueError) as exc:
        if "Ambiguous muxtools configuration" in str(exc):
            raise ValueError("Move the old settings into muxtools.toml and remove [tool.muxtools] and [tool.template] from pyproject.toml.") from exc
        raise ValueError(f"Cannot load project configuration in {ROOT} (muxtools.toml or pyproject.toml): {exc}") from exc
    if project is not None and project.path != path.resolve():
        raise ValueError(f"Unsupported configuration {project.path}. Move [tool.muxtools] settings to {path} under [muxtools].")
    if project is None:
        raise ValueError(f"No [muxtools] section in {path}.")
    assert document is not None
    template = document.get("template")
    if not isinstance(template, dict):
        raise ValueError(f"Missing or invalid [template] section in {path}.")
    return project.settings.model_dump(), template


def episodes_for(
    values: list[str],
    pattern: str,
    episode_format: str = "02d",
    *,
    mux_config: dict[str, Any] | None = None,
    require_special_video: bool = True,
) -> list[str]:
    if not isinstance(episode_format, str):
        raise ValueError("episode_format must be a Python integer format specifier, such as '02d'.")
    try:
        example = format(0, episode_format)
    except ValueError as exc:
        raise ValueError(f"Invalid episode_format {episode_format!r}: {exc}") from exc
    if not example.isascii() or not example.isdecimal():
        raise ValueError("episode_format must produce only ASCII digits.")
    if not values:
        raise ValueError("Specify episode folders, or '*' for all episodes.")
    discovered = False
    if "*" in values:
        if values != ["*"]:
            raise ValueError("'*' cannot be combined with individual episodes.")
        discovered = True
        values = []
        specials = (mux_config or {}).get("specials")
        for path in ROOT.glob(pattern or "*"):
            if not path.is_dir() or path.parent != ROOT:
                continue
            if (
                is_special(path.name)
                and specials is not None
                and any(fnmatchcase(path.name.casefold(), item.casefold()) for item in specials.get("patterns", ["NC*", "OVA*", "SP*"]))
            ):
                if not require_special_video:
                    values.append(path.name)
                    continue
                video_glob = specials.get("video_glob", (mux_config or {}).get("video_glob", "* - $ep$.mkv"))
                video_glob = video_glob.replace("$ep$", escape(path.name))
                video_dir = ROOT / (mux_config or {}).get("video_dir", "video")
                try:
                    find_files(video_glob, dir=video_dir)
                except FileNotFoundError:
                    print(f"Skipping {path.name}: no video found in {video_dir} matching {video_glob!r}.", flush=True)
                else:
                    values.append(path.name)
            elif pattern or not is_special(path.name):
                values.append(path.name)
        values.sort()
        if not values:
            if not pattern:
                if specials is not None:
                    special_folders = "special folders with matching videos" if require_special_video else "recognized special folders"
                    raise ValueError(f"No numbered episode folders or {special_folders} found in {ROOT}.")
                raise ValueError(f"No numbered episode folders found in {ROOT}.")
            raise ValueError(f"No episode folders match {pattern!r} in {ROOT}.")
    normalized = []
    for episode in values:
        if not episode or episode in (".", "..") or Path(episode).name != episode or "/" in episode or "\\" in episode:
            raise ValueError(f"Invalid episode identifier: {episode!r}")
        if not is_special(episode):
            try:
                formatted = format(int(episode), episode_format)
            except ValueError as exc:
                raise ValueError(f"Cannot format episode {episode!r} with episode_format {episode_format!r}: {exc}") from exc
            if not formatted.isascii() or not formatted.isdecimal():
                raise ValueError("episode_format must produce only ASCII digits.")
            normalized.append(formatted)
        else:
            normalized.append(episode)
    if discovered:
        seen: dict[str, str] = {}
        for original, formatted in zip(values, normalized):
            if formatted in seen:
                raise ValueError(
                    f"Episode folders {seen[formatted]!r} and {original!r} both normalize to {formatted!r} for episode_format {episode_format!r}."
                )
            seen[formatted] = original
    elif len(normalized) != len(set(normalized)):
        raise ValueError("An episode was specified more than once.")
    if discovered:
        for original, formatted in zip(values, normalized):
            if original != formatted:
                raise ValueError(f"Episode folder {original!r} must be named {formatted!r} for episode_format {episode_format!r}.")
    return normalized


def _output_glob(episode: str, mux_config: dict[str, Any], config: dict[str, Any]) -> str:
    if is_special(episode):
        return mux_config.get("specials", {}).get("output_glob", config["output_glob"])
    return config["output_glob"]


def selected_sites(config: dict[str, Any], sites: list[str] | None) -> list[str]:
    selected = sites if sites else config.get("upload_sites", [])
    if not selected:
        raise ValueError("No upload sites selected. Set upload_sites in muxtools.toml or pass --site.")
    if len(set(selected)) != len(selected) or any(site not in ("nyaa", "nekobt") for site in selected):
        raise ValueError("Sites must be 'nyaa' and/or 'nekobt', without duplicates.")
    for site in selected:
        names = ("NYAA_USERNAME", "NYAA_PASSWORD") if site == "nyaa" else ("NEKOBT_API_KEY",)
        missing = [name for name in names if not get_env_attr(name, env_file=ROOT / ".env")]
        if missing:
            raise ValueError(f"Missing credentials for {site}: {', '.join(missing)}. Set them in .env or the environment.")
        if site == "nekobt":
            level = config.get("nekobt", {}).get("level")
            if type(level) is not int or not -1 <= level <= 3:
                raise ValueError("Set nekoBT's subtitle level to an integer from -1 to 3 in muxtools.toml.")
    return list(selected)


def _uses_shared_title(config: dict[str, Any], sites: list[str], key: str) -> bool:
    return key in config and any(("name" if site == "nyaa" else "title") not in config.get(site, {}) for site in sites)


def _shared_title(config: dict[str, Any], mux_config: dict[str, Any], sites: list[str], key: str, episode: str | None = None) -> str | None:
    if not _uses_shared_title(config, sites, key):
        return None
    return render_title(config[key], mux_config, episode)


def publish(path: Path, sites: list[str], config: dict[str, Any], *, title: str | None = None) -> None:
    for site in sites:
        print(f"Uploading {path.name} to {site}...", flush=True)
        url = upload_torrent(path, site, config.get(site, {}), title=title, env_file=ROOT / ".env")
        print(f"Uploaded to {site}: {url}", flush=True)


@app.command
def mux(episodes: list[str]) -> None:
    """Mux episode folders. Use '*' to mux every discovered episode."""
    mux_config, config = settings()
    for episode in episodes_for(episodes, config["episode_glob"], mux_config.get("episode_format", "02d"), mux_config=mux_config):
        print(f"Muxing {episode}...", flush=True)
        print(f"Created {mux_episode(episode)}", flush=True)


@app.command
def torrent(episode: str) -> None:
    """Create an episode torrent, or use '*' for the complete output folder."""
    mux_config, config = settings()
    out_dir = ROOT / mux_config["out_dir"]
    if episode == "*":
        source = out_dir
    else:
        episode = episodes_for([episode], config["episode_glob"], mux_config.get("episode_format", "02d"))[0]
        source = find_episode_output(
            episode, output_dir_for(episode, out_dir, mux_config.get("specials", {})), _output_glob(episode, mux_config, config)
        )
    create_torrent(source, ROOT / config["torrent_dir"], config["trackers"])


@app.command
def upload(episodes: list[str] | None = None, *, file: Path | None = None, site: list[str] | None = None) -> None:
    """Upload existing episode torrents, or pass --file for a specific torrent.

    --site may be repeated to override the configured upload sites.
    """
    mux_config, config = settings()
    chosen: list[str] = []
    if file is not None:
        if episodes:
            raise ValueError("Use episode identifiers or --file, not both.")
        paths = [file]
    else:
        if not episodes:
            raise ValueError("Specify episode identifiers, '*' for all episodes, or --file for a torrent.")
        chosen = episodes_for(
            episodes, config["episode_glob"], mux_config.get("episode_format", "02d"), mux_config=mux_config, require_special_video=False
        )
        paths = [find_episode_torrent(ep, ROOT / config["torrent_dir"], _output_glob(ep, mux_config, config)) for ep in chosen]
    for path in paths:
        if not path.is_file():
            raise ValueError(f"Torrent file does not exist: {path}")
    sites = selected_sites(config, site)
    if file is not None:
        title = None
        if _uses_shared_title(config, sites, "batch_title") and Torrent.read(file).mode == "multifile":
            title = _shared_title(config, mux_config, sites, "batch_title")
        titles = [title]
    else:
        titles = [_shared_title(config, mux_config, sites, "special_title" if is_special(ep) else "episode_title", ep) for ep in chosen]
    for path, title in zip(paths, titles):
        publish(path, sites, config, title=title)


@app.command
def release(episodes: list[str], *, site: list[str] | None = None) -> None:
    """Mux and upload episodes; '*' releases the entire output folder as a batch.

    --site may be repeated to override the configured upload sites.
    """
    mux_config, config = settings()
    chosen = episodes_for(episodes, config["episode_glob"], mux_config.get("episode_format", "02d"), mux_config=mux_config)
    sites = selected_sites(config, site)
    torrent_dir = ROOT / config["torrent_dir"]
    batch = episodes == ["*"]
    if batch:
        titles = [_shared_title(config, mux_config, sites, "batch_title")]
    else:
        titles = [_shared_title(config, mux_config, sites, "special_title" if is_special(ep) else "episode_title", ep) for ep in chosen]
    if batch:
        check_torrent_destination(ROOT / mux_config["out_dir"], torrent_dir)
    for index, episode in enumerate(chosen):
        print(f"Muxing {episode}...", flush=True)
        output = mux_episode(episode)
        print(f"Created {output}", flush=True)
        if not batch:
            path = create_torrent(output, torrent_dir, config["trackers"])
            publish(path, sites, config, title=titles[index])
    if batch:
        path = create_torrent(ROOT / mux_config["out_dir"], torrent_dir, config["trackers"])
        publish(path, sites, config, title=titles[0])


def _run(command: App) -> None:
    os.chdir(ROOT)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    try:
        command()
    except (ValueError, OSError, RuntimeError, TorfError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc


def main() -> None:
    _run(app)


def mux_main() -> None:
    _run(App(name="mux", default_command=mux, version=_version))


def torrent_main() -> None:
    _run(App(name="torrent", default_command=torrent, version=_version))


def upload_main() -> None:
    _run(App(name="upload", default_command=upload, version=_version))


def release_main() -> None:
    _run(App(name="release", default_command=release, version=_version))


if __name__ == "__main__":
    main()
