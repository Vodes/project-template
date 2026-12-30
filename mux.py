"""Edit this script to customize how each episode is muxed.

The usual project settings and input patterns live in muxtools.toml.  This
function is called once for each episode selected on the command line.
"""

from pathlib import Path

from muxtools import Premux, SubFile, TitleTMDB, mux
from release_tools import find_file, find_files, is_special, setup_episode


def mux_episode(episode: str) -> Path:
    """Mux one episode and return its final path, including any CRC in its name."""
    # Loads muxtools.toml, including the [muxtools.specials] names and folders.
    setup = setup_episode(episode)
    video = find_file(getattr(setup, "video_glob"), dir=getattr(setup, "video_dir"))

    # Any names are fine: all matching ASS files are merged in path order.
    subtitle_files = find_files(getattr(setup, "subtitle_glob"), dir=setup.episode, required=not is_special(episode))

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

    # Provides $title$ for numbered episodes. Use TmdbConfig for more tags or other episode orders.
    tmdb_id = getattr(setup, "tmdb_id", 0)
    tmdb = TitleTMDB(tmdb_id, season=int(getattr(setup, "season"))) if tmdb_id and not is_special(episode) else None

    premux = Premux(video, subtitles=None, keep_attachments=False)
    Path(setup.out_dir).mkdir(parents=True, exist_ok=True)
    return mux(premux, subtitle_track, *fonts, tmdb=tmdb)
