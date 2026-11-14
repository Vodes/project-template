"""Upload an existing torrent to Nyaa or nekoBT.

Tracker settings come from muxtools.toml; credentials come from the environment or a dotenv file.
The two services have different APIs, so their requests intentionally stay separate.
"""

from __future__ import annotations

import base64
import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import niquests

from .env import get_env_attr


class UploadError(RuntimeError):
    """An upload could not be completed, or a tracker rejected it."""


def _credential(name: str, *, env_file: str | Path = ".env") -> str:
    value = get_env_attr(name, env_file=env_file)
    if not value:
        raise UploadError(f"Set {name} in {env_file} or the environment before uploading.")
    return value


def _response_json(response: Any, service: str) -> dict[str, Any]:
    try:
        data = response.json()
    except ValueError as exc:
        raise UploadError(f"{service} returned an invalid response (HTTP {response.status_code}).") from exc
    if not isinstance(data, dict):
        raise UploadError(f"{service} returned an unexpected response (HTTP {response.status_code}).")
    if response.status_code >= 400 or data.get("error") or data.get("errors"):
        details = data.get("message") or data.get("errors") or f"HTTP {response.status_code}"
        lines = [f"{service} rejected the request: {details}"]
        for label, key in (("Error", "fails"), ("Warning", "warns")):
            lines.extend(f"{label}: {item}" for item in data.get(key, []))
        raise UploadError("\n".join(lines))
    return data


def _upload_response(response: Any, service: str) -> dict[str, Any]:
    try:
        return _response_json(response, service)
    except UploadError as exc:
        if response.status_code < 400 or response.status_code == 408 or response.status_code >= 500:
            raise UploadError(f"{exc} Check the site before retrying.") from exc
        raise


def _nyaa(torrent: Path, config: Mapping[str, Any], *, title: str | None = None, env_file: str | Path = ".env") -> str:
    username = _credential("NYAA_USERNAME", env_file=env_file)
    password = _credential("NYAA_PASSWORD", env_file=env_file)
    fields = {
        "name": config.get("name", title if title is not None else torrent.stem),
        "category": config.get("category", "1_2"),
        "information": config.get("information", ""),
        "description": config.get("description", ""),
        "anonymous": config.get("anonymous", False),
        "hidden": config.get("hidden", True),
        "complete": config.get("complete", False),
        "remake": config.get("remake", False),
        "trusted": config.get("trusted", True),
    }
    try:
        with torrent.open("rb") as file:
            response = niquests.post(
                "https://nyaa.si/api/upload",
                auth=(username, password),
                data={"torrent_data": json.dumps(fields)},
                files={"torrent": (torrent.name, file, "application/x-bittorrent")},
                timeout=60,
            )
    except niquests.RequestException as exc:
        raise UploadError(f"Nyaa request failed: {exc}. Check the site before retrying; the upload may have succeeded.") from exc
    data = _upload_response(response, "Nyaa")
    if data.get("url"):
        return str(data["url"])
    if data.get("id"):
        return f"https://nyaa.si/view/{data['id']}"
    raise UploadError("Nyaa did not return the uploaded torrent's URL or ID; check the site before retrying.")


def _nekobt(torrent: Path, config: Mapping[str, Any], *, title: str | None = None, env_file: str | Path = ".env") -> str:
    key = _credential("NEKOBT_API_KEY", env_file=env_file)
    level = config.get("level")
    if type(level) is not int or not -1 <= level <= 3:
        raise UploadError("Set nekoBT's subtitle level to an integer from -1 to 3 in muxtools.toml.")
    fields: dict[str, Any] = {
        "torrent": base64.b64encode(torrent.read_bytes()).decode("ascii"),
        "title": config.get("title", title if title is not None else torrent.stem),
        "category": 1,
        "video_type": config.get("video_type"),
        "video_codec": config.get("video_codec"),
        "level": level,
        "mtl": config.get("mtl", False),
        "otl": config.get("otl", False),
        "hardsub": config.get("hardsub", False),
        "anonymous": config.get("anonymous", False),
        "hidden": config.get("hidden", False),
        "secondary_groups": config.get("secondary_groups", []),
        "audio_langs": config.get("audio_langs", ""),
        "sub_langs": config.get("sub_langs", ""),
        "fansub_langs": config.get("fansub_langs", ""),
        "description": config.get("description", ""),
        "ignore_warnings": config.get("ignore_warnings", False),
    }
    for key_name in ("primary_group", "mediainfo"):
        if key_name in config:
            fields[key_name] = config[key_name]

    check_keys = {
        "torrent",
        "title",
        "video_type",
        "video_codec",
        "level",
        "mtl",
        "otl",
        "hardsub",
        "primary_group",
        "audio_langs",
        "sub_langs",
        "fansub_langs",
    }
    checks = {name: value for name, value in fields.items() if name in check_keys}
    try:
        response = niquests.put("https://nekobt.to/api/v1/upload/checks", json=checks, cookies={"ssid": key}, timeout=60)
        result = _response_json(response, "nekoBT upload checks")
        checked = result.get("data")
        if not isinstance(checked, dict):
            raise UploadError("nekoBT upload checks returned an unexpected response.")
        if checked.get("title_rewritten"):
            print(f"nekoBT will change the title to: {checked.get('fixed_title', '')}")
        warnings = checked.get("warns", [])
        failures = checked.get("fails", [])
        for message in warnings:
            print(f"nekoBT warning: {message}")
        if failures:
            raise UploadError("nekoBT upload checks failed:\n" + "\n".join(str(message) for message in failures))
        if warnings and not fields["ignore_warnings"]:
            raise UploadError("Resolve nekoBT's warnings or set ignore_warnings = true to upload despite them.")
    except niquests.RequestException as exc:
        raise UploadError(f"nekoBT upload checks failed: {exc}") from exc
    try:
        response = niquests.post("https://nekobt.to/api/v1/upload", json=fields, cookies={"ssid": key}, timeout=60)
    except niquests.RequestException as exc:
        raise UploadError(f"nekoBT request failed: {exc}. Check the site before retrying; the upload may have succeeded.") from exc
    result = _upload_response(response, "nekoBT")
    data = result.get("data")
    if not isinstance(data, dict) or not data.get("id"):
        raise UploadError("nekoBT did not return the uploaded torrent's ID; check the site before retrying.")
    return f"https://nekobt.to/torrents/{data['id']}"


def upload_torrent(torrent_path: Path, site: str, config: Mapping[str, Any], *, title: str | None = None, env_file: str | Path = ".env") -> str:
    """Upload one existing torrent and return its public URL.

    ``config`` contains the chosen tracker's settings, excluding credentials.
    A tracker-specific name or title overrides ``title``, which defaults to the torrent filename.
    ``env_file`` supplies fallback credentials when they are not in the environment.
    A timeout or interrupted connection can leave an upload's status uncertain;
    check the tracker before retrying.
    """
    torrent = Path(torrent_path)
    if not torrent.is_file():
        raise UploadError(f"Torrent file does not exist: {torrent}")
    if site == "nyaa":
        return _nyaa(torrent, config, title=title, env_file=env_file)
    if site == "nekobt":
        return _nekobt(torrent, config, title=title, env_file=env_file)
    raise UploadError(f"Unknown tracker: {site}")
