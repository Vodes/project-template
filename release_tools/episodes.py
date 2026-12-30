"""Select episodes and resolve their settings."""

from collections.abc import Mapping
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

from muxtools import Setup

from .files import find_files
from .names import expand_glob, expand_out_dir, expand_out_name


def is_special(episode: str) -> bool:
    """Return whether an identifier is not an ASCII decimal episode number."""
    return not (episode.isascii() and episode.isdecimal())


def episode_settings(episode: str, settings: Mapping[str, Any]) -> dict[str, Any]:
    """Return [muxtools] settings for one episode, with specials overrides and out_dir/video_glob tokens applied."""
    result = dict(settings)
    result["out_dir"] = expand_out_dir(settings)
    if is_special(episode):
        specials = settings.get("specials", {})
        result.update({key: specials[key] for key in ("video_glob", "out_name", "mkv_title_naming") if key in specials})

        key, default = ("nc_folder", "Extras") if episode.upper().startswith("NC") else ("folder", "Specials")
        root = Path(result["out_dir"])
        target = root / specials.get(key, default)
        if not target.resolve().is_relative_to(root.resolve()):
            raise ValueError(f"[muxtools.specials] {key} must stay inside out_dir.")
        result["out_dir"] = str(target)
    if "out_name" in result:
        result["out_name"] = expand_out_name(result["out_name"], settings)
    if "video_glob" in result:
        result["video_glob"] = expand_glob(result["video_glob"], settings, episode)
    return result


def setup_episode(episode: str) -> Setup:
    """Create the muxtools Setup for an episode or special from muxtools.toml."""
    setup = Setup(episode)
    current = setup.model_dump()
    for key, value in episode_settings(episode, current).items():
        if value != current[key]:
            setup.edit(key, value)
    return setup


def _format_episode(episode: str, episode_format: str) -> str:
    try:
        formatted = format(int(episode), episode_format)
    except (TypeError, ValueError):
        formatted = ""
    if not formatted.isascii() or not formatted.isdecimal():
        raise ValueError(f"episode_format must be an integer format such as '02d', not {episode_format!r}.")
    return formatted


def _discover(settings: Mapping[str, Any], root: Path, episode_format: str, require_video: bool) -> list[str]:
    patterns = settings.get("specials", {}).get("patterns", [])
    # A show name such as "Spy x Family" could otherwise make the output folder look like a special.
    output = Path(expand_out_dir(settings)).parts[0].casefold()
    episodes = []
    for name in sorted(path.name for path in root.iterdir() if path.is_dir()):
        if name.casefold() == output:
            continue
        if not is_special(name):
            expected = _format_episode(name, episode_format)
            if name != expected:
                raise ValueError(f"Episode folder {name!r} must be named {expected!r} for episode_format {episode_format!r}.")
        elif not any(fnmatchcase(name.casefold(), pattern.casefold()) for pattern in patterns):
            continue
        elif require_video:
            resolved = episode_settings(name, settings)
            video_glob, video_dir = resolved.get("video_glob"), root / resolved.get("video_dir", ".")
            if video_glob and not find_files(video_glob, dir=video_dir, required=False):
                print(f"Skipping {name}: no video found in {video_dir} matching {video_glob!r}.", flush=True)
                continue
        episodes.append(name)
    if not episodes:
        raise ValueError(f"No episode folders found in {root}.")
    return episodes


def select_episodes(values: list[str] | None, settings: Mapping[str, Any], root: Path, *, require_video: bool = True) -> list[str]:
    """Normalize episode identifiers, or discover all episode folders for '*'.

    With ``require_video``, discovered specials without a source video are skipped.
    """
    if not values:
        raise ValueError("Specify episodes, or '*' for all episodes.")
    episode_format = settings.get("episode_format", "02d")
    if values == ["*"]:
        return _discover(settings, root, episode_format, require_video)
    if "*" in values:
        raise ValueError("'*' cannot be combined with individual episodes.")

    episodes = []
    for episode in values:
        if episode in ("", ".", "..") or "/" in episode or "\\" in episode or Path(episode).name != episode:
            raise ValueError(f"Invalid episode identifier: {episode!r}")
        episodes.append(episode if is_special(episode) else _format_episode(episode, episode_format))
    if len(episodes) != len(set(episodes)):
        raise ValueError("An episode was specified more than once.")
    return episodes
