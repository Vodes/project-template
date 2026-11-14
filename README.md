# Muxtools project template

Mux episodes, create torrents, and optionally upload releases to Nyaa and nekoBT.

## Setup

1. Create a repository from this template and [install uv](https://docs.astral.sh/uv/getting-started/installation/).
2. Install the project and its configured muxtools binaries:

   ```sh
   uv sync
   uv run mt bin sync
   ```

3. Edit `[tool.muxtools]` in `pyproject.toml`: set `show_name`, `out_dir`,
   `out_name`, `video_dir`, `video_glob`, `subtitle_glob`, `subtitle_name`,
   and `subtitle_language` for your project. `$show$`, `$ep$`, and `$crc32$`
   in `out_name` are muxtools tokens.
4. Put source videos in `video/` and each episode's ASS files in a root folder
   such as `01/` or `02/`. The default video pattern matches filenames ending
   in ` - S01E01.mkv`, ` - S01E02.mkv`, and so on.

`episode_format = "02d"` formats numeric arguments such as `1` and `01` as
`01` for the folder name and `$ep$`. Use `"03d"` for `001` folders. Discovered
numeric folders must match this format. For another season or naming scheme,
update `video_glob`, `out_name`, `mkv_title_naming`, and `output_glob`.

The default `mux.py` merges all matching ASS files in path order, keeps the
source video and audio, replaces its subtitles, and collects project fonts
without searching system fonts. Review font warnings before releasing. Edit
`mux.py` for different tracks, chapters, or subtitle processing.

## Commands

Run commands from the project folder:

```sh
uv run mux 1                 # Mux one episode
uv run mux 1 2               # Mux selected episodes
uv run mux '*'               # Mux discovered episodes
uv run torrent 1             # Torrent one existing mux
uv run torrent '*'           # Torrent the entire output folder
uv run upload 1              # Upload an existing episode torrent
uv run upload '*'            # Upload each discovered episode torrent
uv run upload --file 'torrents/my-batch.torrent'
uv run upload 1 --site nyaa  # Override configured sites; --site can be repeated
uv run release 1 2           # Mux, torrent, and upload each episode separately
uv run release '*'           # Mux all discovered episodes and upload one batch
```

Quote `'*'` so your shell does not expand it. Episode discovery uses
`[tool.template].episode_glob`; explicit identifiers can also name other root
folders such as `NCOP`. Do not combine `'*'` with individual episodes.

**Batch torrents include every file in `out_dir`, including old files and
extras.** Check the folder before using `torrent '*'` or `release '*'`. Set
`out_dir` to the desired batch folder name before muxing. Torrents go to
`torrents/` by default and existing torrents are not overwritten. Batch
folders must contain non-empty data and cannot contain symbolic links.

## Torrents and uploads

Configure `trackers` in `[tool.template]`. If you change `out_name`, update
`output_glob` to match exactly one mux per episode; it must contain `$ep$`.
This is a filename glob, so square brackets are special: use `*` around a CRC
or escape the brackets. `$ep$` in video and output patterns is the formatted
folder name.

Uploads are disabled by default. Set `upload_sites = ["nyaa", "nekobt"]` (or
just the site you use) in `[tool.template]`, and configure metadata in
`[tool.template.nyaa]` and `[tool.template.nekobt]`. nekoBT requires `level`;
Nyaa uploads are hidden by default. Copy `.env.example` to `.env` and fill in
the credentials for your sites. `.env` is ignored by Git; existing shell
environment variables take precedence. Quote values containing spaces or `#`;
inside quotes, write `\\` for a literal backslash. `${...}` is not expanded.

nekoBT checks uploads first. Review reported warnings before setting
`ignore_warnings = true`. Uploads stop on failure; successful uploads remain
on their sites. If an upload times out or returns a server error, check the
tracker before retrying, then seed the torrent with your torrent client.

## Customization and help

Edit `mux.py` to use muxtools directly or the included helpers:

```python
from release_tools import extract_subtitle, find_file, find_files

dialogue = find_file("*dialogue*.ass", dir=setup.episode)
signs = find_files("*signs*.ass", dir=setup.episode)
subtitle = extract_subtitle(video, lang="en")
```

`find_file` requires one match; `find_files` requires at least one. See the
helper docstrings for options, including `get_env_attr` for `.env` values. Run
`uv run fansub --help` or `uv run torrent --help` for command options.

- [Muxtools guide and examples](https://muxtools.vodes.pw/)
- [Muxtools binary management](https://muxtools.vodes.pw/guide/binary-management/)
- [Nyaa upload options](https://github.com/Myaamori/SubKt/blob/master/docs/subkt/myaa.subkt.tasks/-nyaa/index.md)
- [nekoBT upload API](https://wiki.nekobt.to/technical-details/json/#upload-torrent)
