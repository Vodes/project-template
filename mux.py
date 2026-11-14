"""Edit this script to customize how each episode is muxed.

The usual project settings and input patterns live in pyproject.toml.  This
function is called once for each episode selected on the command line.
"""

from glob import escape
from pathlib import Path

from muxtools import Premux, Setup, SubFile, mux
from release_tools import find_file, find_files


def mux_episode(episode: str) -> Path:
    """Mux one episode and return its final path, including any CRC in its name."""
    setup = Setup(episode)

    # Put the source video in video_dir. $ep$ is the episode folder name.
    video_glob = getattr(setup, "video_glob").replace("$ep$", escape(setup.episode))
    video = find_file(video_glob, dir=getattr(setup, "video_dir"))

    # Any names are fine: all matching ASS files are merged in path order.
    subtitle_files = find_files(getattr(setup, "subtitle_glob"), dir=setup.episode)

    # Video timestamps are used if you add subtitle shifts or song merges.
    setup.set_default_sub_timesource(video)
    subtitles = SubFile(subtitle_files)

    # Examples of additional processing:
    # subtitles.merge("songs/OP.ass", "opsync", "sync")
    # subtitles.clean_garbage().clean_extradata()
    # See the muxtools documentation for chapters and additional tracks.
    fonts = subtitles.collect_fonts(use_system_fonts=False)
    premux = Premux(video, subtitles=None, keep_attachments=False)
    Path(setup.out_dir).mkdir(parents=True, exist_ok=True)
    return mux(
        premux,
        subtitles.to_track(getattr(setup, "subtitle_name"), getattr(setup, "subtitle_language")),
        *fonts,
    )
