# Muxtools project template

Mux episodes, create torrents, and optionally upload releases to Nyaa and nekoBT.

## Setup

1. Create a repository from this template and [install uv](https://docs.astral.sh/uv/getting-started/installation/).
2. Open a terminal in the project folder and install the project and its
   configured muxtools binaries:

   ```sh
   uv sync
   uv run mt bin sync
   ```

3. In `pyproject.toml`, set `show_name` and `group` in `[tool.muxtools]`.
   Adjust paths and subtitle settings if needed. `$group$`, `$show$`, `$ep$`,
   and `$crc32$` in `out_name` are muxtools tokens.
4. Put source videos in `video/` and each episode's ASS files in a root folder
   such as `01/` or `02/`. For example:

   ```text
   project/
   ├── 01/dialogue.ass
   ├── 02/dialogue.ass
   ├── NCOP1/                 # ASS files are optional for specials
   ├── fonts/MyFont.ttf
   └── video/
       ├── Example Show - S01E01.mkv
       ├── Example Show - S01E02.mkv
       └── Example Show - NCOP1.mkv
   ```

   The default `video_glob` matches filenames ending exactly in
   ` - S01E01.mkv`, ` - S01E02.mkv`, and so on; change it in `pyproject.toml`
   for other names.

`episode_format = "02d"` formats numeric arguments such as `1` and `01` as
`01` for the folder name and `$ep$`. Use `"03d"` for `001` folders. Discovered
numeric folders must match this format. For season 2, change `S01E` to `S02E`
in `[tool.muxtools]`'s `video_glob`, `out_name`, and `mkv_title_naming`, and
in `[tool.template]`'s `output_glob`.
Specials have their own `patterns`, `video_glob`, `out_name`,
`mkv_title_naming`, and `output_glob` under `[tool.muxtools.specials]`.
Patterns recognize folders during wildcard discovery; any explicitly selected
nonnumeric identifier is treated as a special. Adjust these settings for your
folder and filename conventions. Specials without ASS files can be muxed.

The default `mux.py` merges all matching ASS files into one track in path
order, so keep backups and alternate tracks outside the matching files. It
keeps the source video and audio, removes its subtitles, and adds a subtitle
track when matching ASS files exist. It collects project fonts without searching
system fonts. Source attachments are stripped, so put
needed fonts under the project folder. Edit `mux.py` for different tracks,
chapters, or subtitle processing.

## Commands

Run commands from the project folder:

For the first episode, run `uv run mux 1`, review its font warnings and play
the resulting file, then run `uv run torrent 1`. After configuring uploads, use
`uv run upload 1` for that torrent. Use combined release commands for later
episodes if desired.

```sh
uv run mux 1                 # Mux one episode
uv run mux 1 2               # Mux selected episodes
uv run mux NCOP1             # Mux one special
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

Quote `'*'` so your shell does not expand it. By default, discovery includes
numbered root folders and recognized special folders. For `mux '*'` and
`release '*'`, recognized specials without matching videos are reported and
skipped. `upload '*'` does not require videos, but each discovered folder must
have an existing torrent. Set a nonempty `[tool.template].episode_glob` to
choose other folders; their videos are checked when muxing. Do not combine
`'*'` with individual episodes.

Individual and batch muxes use the same layout. Numbered episodes go directly
in `out_dir`, names starting with `NC` (case-insensitive) go in `Extras`, and
other nonnumeric specials go in `Specials`:

```text
premux/
├── [Group] Example Show - S01E01 [CRC].mkv
├── Extras/[Group] Example Show - NCOP1 [CRC].mkv
└── Specials/[Group] Example Show - OVA1 [CRC].mkv
```

Change `nc_folder` and `folder` in `[tool.muxtools.specials]` to choose other
folder names relative to `out_dir`. If you already have specials in the root,
move them to the corresponding folder before creating individual torrents.
**Batch torrents use the entire `out_dir` as-is**, including old files and
extras. Check it before using `torrent '*'`
or `release '*'`. Set `out_dir` to the desired batch folder name before muxing,
for example `out_dir = "[Group] Example Show Batch"`; that folder name becomes
the default torrent title. Torrents go to `torrents/` by default and are not
overwritten. Batch folders must contain non-empty data and cannot contain
symbolic links.

## Torrents and uploads

Configure `trackers` in `[tool.template]`. If you change either `out_name`,
update its corresponding `output_glob` to match exactly one mux; it must
contain `$ep$`.
This is a filename glob, so square brackets are special: use `*` around a CRC
or escape the brackets. `$ep$` in video and output patterns is the formatted
folder name.

Uploads are disabled by default. Set `upload_sites = ["nyaa", "nekobt"]` (or
just the site you use) in `[tool.template]`, and configure metadata in
`[tool.template.nyaa]` and `[tool.template.nekobt]`. nekoBT requires a subtitle
`level` ([level guide](https://wiki.nekobt.to/info/sub-levels/));
Nyaa uploads are hidden by default. Copy `.env.example` to `.env` and fill in
the credentials for your sites. `.env` is ignored by Git; existing shell
environment variables take precedence. Quote values containing spaces or `#`;
inside quotes, write `\\` for a literal backslash. `${...}` is not expanded.

nekoBT checks uploads first. Review reported warnings before setting
`ignore_warnings = true`. Uploads stop on failure; successful uploads remain
on their sites. If an upload times out or returns a server error, check the
tracker before retrying, then seed the torrent with your torrent client.
For example, if `release 1 2` uploaded episode 1 to Nyaa but failed on nekoBT
before starting episode 2, check both sites. If episode 1 is missing on nekoBT,
run `uv run upload 1 --site nekobt`, then `uv run release 2`.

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
