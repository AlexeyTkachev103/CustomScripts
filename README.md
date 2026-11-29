# CustomScripts

Run file conversions from a browser. All scripts share two folders: `data/input/` for your files and `data/output/` for results.

## Start the dashboard

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run:

```sh
git clone https://github.com/AlexeyTkachev103/CustomScripts.git
cd CustomScripts
uv sync --locked
uv run python -m app
```

Open **http://127.0.0.1:5000**. Already have the project? Skip the clone and run the last two commands inside `CustomScripts/`.

**On a server:** start the app the same way. On your own computer, run `ssh -N -L 5000:127.0.0.1:5000 user@server` and open the same address. Keep port 5000 private; the dashboard has no login.

## Available scripts

| Script | What it does | What you need |
|---|---|---|
| MarkdownMerge | Combines `.md` files, oldest first, into `union.md`. | Nothing extra |
| Kindle2Obsidian | Turns Kindle clippings (`.txt`) into one Markdown note per book. | Nothing extra |
| Media2Audio | Extracts audio from video or converts audio to MP3, M4A, AAC, FLAC or WAV. | FFmpeg (`ffmpeg` and `ffprobe`) |
| WebM2MP4 | Converts `.webm` videos to H.264 `.mp4` files. | FFmpeg with `libx264` |
| Heic2Jpg | Converts `.heic` and `.heif` photos to `.jpg`. | ImageMagick 7 (`magick`) with HEIC decoding |

## Try a script

1. Choose **MarkdownMerge** on the left. Click **View source → Approve this version** if you trust the code.
2. Upload two Markdown files or copy them to `data/input/` on the machine running the app. Compatible files appear in bold.
3. Click **Run**. Download `union.md` on the right or open it in `data/output/`. To generate it again, move the old result first: existing files are never overwritten.

## Add a script

Save a file in `scripts/`, for example `scripts/uppercase_text.py`. `TOOL` tells the dashboard what to display and which files to accept. `run(ctx)` does the work:

```python
TOOL = {'api': 1, 'name': 'Uppercase text', 'extensions': ['.txt']}


def run(ctx):
    def convert(source):
        text = source.read_text(encoding='utf-8')
        ctx.write_text(source.stem + '.upper.txt', text.upper())

    ctx.batch(convert)
```

Add a matching test in `tests/test_uppercase_text.py` (see `tests/test_markdown_merge.py` for an example). Run the tests from the project folder:

```sh
uv run python -m unittest discover -v
```

Click **Rescan**, select the new script, then **View source → Approve this version**. No restart needed.
