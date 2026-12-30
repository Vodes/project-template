# Muxtools project template

Mux episodes, create torrents, and optionally upload releases to Nyaa and nekoBT.

## Setup

1. Create a repository from this template and [install uv](https://docs.astral.sh/uv/getting-started/installation/).
2. Open a terminal in the project folder and install the project and its muxtools binaries:

   ```sh
   uv sync
   uv run mt bin sync
   ```

3. In `muxtools.toml`, set `show_name`, `group`, and `season` under `[muxtools]`.
4. Put source videos in `video/` and each episode's ASS files in a root folder:

   ```text
   project/
   ├── 01/dialogue.ass
   ├── 02/dialogue.ass
   ├── NCOP1/                 # Subtitles are optional for specials
   ├── fonts/MyFont.ttf
   └── video/
       ├── Example Show - S01E01.mkv
       ├── Example Show - S01E02.mkv
       └── Example Show - NCOP1.mkv
   ```

The default `video_glob` matches filenames ending in ` - S01E01.mkv`,
` - S01E02.mkv`, and so on.<br>
Change it in `muxtools.toml` for other filenames.<br>
Specials use their own `video_glob`, `out_name`, and `mkv_title_naming` under
`[muxtools.specials]`.

`episode_format = "02d"` formats `1` and `01` as `01` for the folder name and
`$ep$`.<br>
Use `"03d"` for `001` folders. Discovered numeric folders must match the format.

Names, `video_glob`, `out_dir`, and upload titles can use `$show$` and any text
setting from `[muxtools]`, such as `$group$` or `$season$`.<br>
`$ep$` works everywhere except `out_dir` and `batch_title`.

To include episode titles in the MKV title, set `tmdb_id` to the number in the
show's TMDB URL, such as `95479` for `themoviedb.org/tv/95479`.<br>
This fills `$title$` in `mkv_title_naming` for numbered episodes, using `season`.
Without it, `$title$` is left out with a warning.

## Muxing

For your first episode, run `uv run mux 1`, review the font warnings, and play
the result.<br>
Then run `uv run torrent 1` to create its torrent.

```sh
uv run mux 1                 # Mux one episode
uv run mux 1 2               # Mux selected episodes
uv run mux NCOP1             # Mux one special
uv run mux '*'               # Mux all discovered episodes
uv run torrent 1             # Torrent an existing mux
uv run upload 1              # Upload an existing torrent
uv run upload 1 --site nyaa  # Override configured sites; --site can be repeated
uv run release 1 2           # Mux, torrent, and upload each episode separately
```

Every command accepts several episodes, or `'*'` to handle each episode
separately.<br>
Quote `'*'` so your shell does not expand it.

For a batch, use `--batch` instead of episodes:

```sh
uv run release --batch       # Mux all episodes, then upload one batch torrent

# Or step by step:
uv run mux '*'
uv run torrent --batch
uv run upload --batch
```

`'*'` and `release --batch` include numbered folders and specials matching
`[muxtools.specials].patterns`. Other folders can be muxed by name as specials.<br>
Specials without a matching video are reported and skipped, except by
`upload '*'`, which needs a torrent for every folder.

Matching ASS files are merged in path order, so keep backups and alternate
tracks outside the matching files.<br>
The default `mux.py` keeps source video and
audio, removes source subtitles and attachments, and adds a subtitle track when
ASS files exist.<br>
Put needed fonts in the project folder; system fonts aren't searched.

## Output and batch torrents

Individual and batch muxes use the same layout:

```text
[Group] Example Show S01/
├── [Group] Example Show - S01E01 [CRC].mkv
├── Extras/[Group] Example Show - NCOP1 [CRC].mkv
└── Specials/[Group] Example Show - OVA1 [CRC].mkv
```

Numbered episodes go in `out_dir`, `NC*` specials go in `Extras`, and other
specials go in `Specials`.<br>
Change `nc_folder` and `folder` under
`[muxtools.specials]` to use different folder names.

**A batch torrent contains every file in `out_dir`, including old or extra
files.** Check the folder before using `--batch`.

`out_dir` is also the batch torrent's name, so set it before muxing.<br>
Characters that filenames can't contain, such as `:`, are dropped from token
values in `out_dir` and `out_name`. Titles keep them.<br>
Torrents go to `torrents/` by default and aren't overwritten.<br>
The torrent folder must be outside `out_dir`;
batch folders must contain non-empty data and cannot contain links or junctions.

`torrent` and `upload` find files by `out_name`, so change names there rather
than in `mux.py`, and keep `$ep$` in them.<br>
If an episode has several muxes with different CRCs, remove the old ones first.

## Uploads

Uploads are disabled by default:

1. Set `upload_sites` under `[template]` to `["nyaa"]`, `["nekobt"]`, or
   `["nyaa", "nekobt"]` for both.
2. Configure metadata under `[template.nyaa]` and `[template.nekobt]`.
   Nyaa uploads are hidden by default; nekoBT requires a subtitle
   `level` ([level guide](https://wiki.nekobt.to/info/sub-levels/)).
3. Copy `.env.example` to `.env` and fill in your credentials.

`.env` is ignored by Git, and existing environment variables take precedence.<br>
Quote values containing spaces or `#`; inside quotes, `\\` means a literal
backslash. `${...}` is not expanded.

Set `episode_title`, `special_title`, and `batch_title` under `[template]` to
choose upload titles for both sites. For example:

```toml
batch_title = "[$group$] $show$ S$season$ v2 (BD 1080p HEVC) [Dual Audio] | Sorcery Fight S1"
```

`--batch` uses `batch_title`, which cannot contain `$ep$`.<br>
Media, CRC, and TMDB tokens aren't available in titles; unknown tokens stop the
upload.

nekoBT checks uploads first. Resolve any warnings or set
`ignore_warnings = true` to upload despite them.

Uploads stop on failure; successful uploads remain on their sites.<br>
After a timeout or server error, check the site before retrying, then seed once
the upload is confirmed.<br>
For example, use `uv run upload 1 --site nekobt` to retry
only episode 1 on nekoBT.

## Customization and help

Edit `mux.py` for different tracks, chapters, or subtitle processing. The
included helpers can find files or extract a subtitle track:

```python
from release_tools import extract_subtitle, find_file, find_files

dialogue = find_file("*dialogue*.ass", dir=setup.episode)
signs = find_files("*signs*.ass", dir=setup.episode)
subtitle = extract_subtitle(video, lang="en")
```

`find_file` requires one match; `find_files` requires at least one.<br>
See the helper docstrings for options. `get_env_attr` can read `.env` values.

Run `uv run upload --help`, or `--help` on any other command, for its options.

- [Muxtools guide and examples](https://muxtools.vodes.pw/)
- [Muxtools binary management](https://muxtools.vodes.pw/guide/binary-management/)
- [Nyaa upload options](https://github.com/Myaamori/SubKt/blob/master/docs/subkt/myaa.subkt.tasks/-nyaa/index.md)
- [nekoBT upload API](https://wiki.nekobt.to/technical-details/json/#upload-torrent)
