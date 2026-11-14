"""Edit this script to customize how each episode is muxed.

The usual project settings and input patterns live in pyproject.toml.  This
function is called once for each episode selected on the command line.
"""

from glob import escape
from pathlib import Path

from muxtools import Premux, Setup, SubFile, mux
from release_tools import find_file, find_files
from release_tools.episodes import is_special, output_dir_for


def mux_episode(episode: str) -> Path:
    """Mux one episode and return its final path, including any CRC in its name."""
    setup = Setup(episode)
    special = is_special(episode)
    settings = getattr(setup, "specials", {})
    setup.edit("out_dir", str(output_dir_for(episode, setup.out_dir, settings)))

    if special:
        if "out_name" in settings:
            setup.edit("out_name", settings["out_name"])
        if "mkv_title_naming" in settings:
            setup.edit("mkv_title_naming", settings["mkv_title_naming"])

    # Put the source video in video_dir. $ep$ is the episode folder name.
    video_glob = getattr(setup, "video_glob")
    if special:
        video_glob = settings.get("video_glob", video_glob)
    video_glob = video_glob.replace("$ep$", escape(setup.episode))
    video = find_file(video_glob, dir=getattr(setup, "video_dir"))

    # Any names are fine: all matching ASS files are merged in path order.
    subtitle_files = find_files(getattr(setup, "subtitle_glob"), dir=setup.episode, required=not special)

    subtitle_track = None
    fonts = []
    if subtitle_files:
        # Video timestamps are used if you add subtitle shifts or song merges.
        setup.set_default_sub_timesource(video)
        subtitles = SubFile(subtitle_files)

        # Examples of additional processing:
        # subtitles.merge("songs/OP.ass", "opsync", "sync")
        # subtitles.clean_garbage().clean_extradata()
        # See the muxtools documentation for chapters and additional tracks.
        fonts = subtitles.collect_fonts(use_system_fonts=False)
        subtitle_track = subtitles.to_track(getattr(setup, "subtitle_name"), getattr(setup, "subtitle_language"))

    premux = Premux(video, subtitles=None, keep_attachments=False)
    Path(setup.out_dir).mkdir(parents=True, exist_ok=True)
    return mux(premux, subtitle_track, *fonts)
