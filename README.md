# yt-cli

A lightweight YouTube scraper that selectively downloads video, audio, metadata, and transcripts with no YouTube Data API key required.

---

## Features

- **Interactive TUI**: checkbox menu with keyboard navigation; no arguments needed
- **CLI mode**: pass a URL and flags for scripting / automation
- **Selective downloads**: choose any combination of:
  - Video stream (highest resolution, no audio)
  - Audio stream (best quality `.m4a` / `.webm`)
  - Video + Audio as separate files
  - Video + Audio merged into a single `.mp4` (requires `ffmpeg`)
  - Metadata JSON (title, views, description, keywords, …)
  - Transcript (stored in JSON; optionally exported as a `.txt` file)
- **No Google API key**: all features work without any account or credentials
- **Zero extra dependencies**: only 3 pip packages on top of the stdlib

---

## Requirements

- Python 3.9+
- `ffmpeg` in `$PATH` (only needed for the "merged" video+audio option)

---

## Setup

```bash
git clone <repo-url>
cd yt-scrap

python -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

**`requirements.txt`**

```
pytubefix>=10.9.0
youtube-transcript-api>=1.0.0
requests>=2.28.0
```

---

## Usage

### Interactive mode (recommended)

Run with no arguments to open the interactive menu:

```bash
python yt-cli.py
```

**Flow:**

1. Enter a YouTube URL
2. The tool fetches the video title, author, and duration
3. A checkbox menu appears - navigate and select what you want:

```
  ────────────────────────────────────────────────────
  │  yt-scrap  ·  YouTube Scraper                   │
  ────────────────────────────────────────────────────

  ▶  YouTube URL
  › https://youtu.be/XGtWsfnnvh0

  Fetching video info…

  Title :  The genius of Rust's memory model
  Author:  Let's Get Rusty
  Length:  11:21

  What would you like to download?

  ▶ [ ]  Video only               Highest-res video stream, no audio  (.mp4)
    [✓]  Video + Audio (merged)   Single muxed file via ffmpeg         (.mp4)
    [ ]  Video + Audio (separate) Two files: video stream + audio stream
    [ ]  Audio only               Best-quality audio stream            (.m4a/.webm)
    [✓]  Transcript               Captions / auto-subs                 (JSON + .txt)

  ↑↓ move  space toggle  a all  c clear  enter confirm  q quit
```

4. If you chose Video or Audio and multiple streams exist, you will be prompted to select a quality.
5. Optionally enter a custom output directory (leave blank to auto-name from the video title)

**Keyboard controls**

| Key | Action |
|-----|--------|
| `↑` / `↓` or `k` / `j` | Move cursor |
| `Space` | Toggle checkbox |
| `a` | Select all |
| `c` | Clear all |
| `Enter` | Confirm and start |
| `q` / `Ctrl-C` | Quit |

---

### CLI mode

Pass a URL directly to skip the interactive menu:

```bash
python yt-cli.py <url> [output_dir] [flags]
```

All features are enabled by default. Use `--no-<flag>` to skip anything you don't need.

**Flags**

| Flag | Default | Description |
|------|---------|-------------|
| `--transcript` / `--no-transcript` | on | Fetch transcript |
| `--video` / `--no-video` | on | Download video stream |
| `--audio` / `--no-audio` | on | Download audio stream |
| `--merge` | off | Mux video + audio into one `.mp4` via ffmpeg and delete the separate tracks |
| `--txt` | off | Also save the transcript as a plain `.txt` file |
| `--video-res` | `None` | Video resolution to download, e.g., `1080p` (default: highest) |
| `--audio-quality` | `None` | Audio bitrate to download, e.g., `128kbps` (default: highest) |

**Examples**

```bash
# Everything (default)
python yt-cli.py https://youtu.be/XGtWsfnnvh0

# Transcript only - no media downloads
python yt-cli.py <url> --no-video --no-audio --txt

# Audio only, into a specific folder
python yt-cli.py <url> my_folder --no-video --no-transcript

# Video + audio merged into one file, specific video resolution
python yt-cli.py <url> --merge --no-transcript --video-res 1080p

# Just the metadata JSON
python yt-cli.py <url> --no-video --no-audio --no-transcript
```

---

## Output structure

All files are saved under `output/<video-title>/` (sanitised), e.g. `output/The_genius_of_Rust_s_memory_model/`. Falls back to the bare video ID if the title can't be fetched.

```
output/
└── The_genius_of_Rust_s_memory_model/
    ├── metadata.json                          # always written
    ├── video_The genius of Rust's memory model.mp4   # if video selected
    ├── audio_The genius of Rust's memory model.m4a   # if audio selected
    ├── The_genius_of_Rust_s_memory_model.mp4         # if merged selected
    └── The_genius_of_Rust_s_memory_model_transcript.txt  # if transcript + txt
```

### `metadata.json` schema

```jsonc
{
  "video_id": "XGtWsfnnvh0",
  "source_url": "https://youtu.be/XGtWsfnnvh0",

  // always present
  "basic_info": {
    "title": "The genius of Rust's memory model",
    "author": "Let's Get Rusty",
    "channel_id": "UCpeX4D-ArTrsqvhLapAHprQ",
    "publish_date": "2023-04-15T00:00:00",
    "length_seconds": 681,
    "views": 123456,
    "description": "...",
    "rating": null,
    "keywords": ["rust", "memory", ...],
    "thumbnail_url": "https://i.ytimg.com/...",
    "age_restricted": false,
    "video_id": "XGtWsfnnvh0",
    "scraped_at": "2026-06-23T11:30:00.000000"
  },

  // present when Transcript is selected
  "transcript": {
    "available": true,
    "segments": [
      { "text": "Docker compose is amazing", "start": 0.04, "duration": 4.56 },
      ...
    ]
    // "error" key present instead if transcript unavailable
  }


  // always present
  "downloads": {
    "video":  { "path": "...", "resolution": "1080p", "fps": 30, "mime_type": "video/mp4", "filesize_bytes": 123456789 }, // path is null if --merge was used and files were deleted
    "audio":  { "path": "...", "abr": "128kbps", "mime_type": "audio/mp4", "filesize_bytes": 12345678 }, // path is null if --merge was used
    "merged": "/absolute/path/to/merged.mp4"   // null if not requested or ffmpeg failed
  },

  // present when Transcript is selected
  "transcript": {
    "available": true,
    "segments": [
      { "text": "Docker compose is amazing", "start": 0.04, "duration": 4.56 }
    ]
    // "error" key present instead if transcript unavailable
  }
}
```

**Reconstructing plain text from transcript segments:**

```python
import json

with open('metadata.json') as f:
    data = json.load(f)

text = ' '.join(s['text'] for s in data['transcript']['segments'])
print(text)
```

---

## Using as a library

```python
import importlib
yt_cli = importlib.import_module('yt-cli')
YouTubeScraper = yt_cli.YouTubeScraper

scraper = YouTubeScraper()

# Full scrape
result = scraper.scrape('https://youtu.be/XGtWsfnnvh0')

# Selective - transcript + metadata only, no media
result = scraper.scrape(
    url='https://youtu.be/XGtWsfnnvh0',
    fetch_transcript=True,
    export_transcript_txt=True,
    download_video=False,
    download_audio=False,
)

# Merged video+audio only (at specific video quality)
result = scraper.scrape(
    url='https://youtu.be/XGtWsfnnvh0',
    fetch_transcript=False,
    download_video=True,
    download_audio=True,
    merge_av=True,
    video_resolution='1080p',
)

# Individual methods
video_id = scraper.extract_video_id('https://youtu.be/XGtWsfnnvh0')
transcript = scraper.get_transcript(video_id)
```

### `scrape()` parameters

| Parameter               | Type   | Default    | Description                                                             |                                                                |
| -------------------------| --------| ------------| -------------------------------------------------------------------------| ----------------------------------------------------------------|
| `url`                   | `str`  | (required) | YouTube video URL                                                       |                                                                |
| `output_dir`            | `str \ | None`      | `None`                                                                  | Output folder; defaults to `output/<video-title>/`             |
| `fetch_transcript`      | `bool` | `True`     | Fetch captions / auto-generated transcript                              |                                                                |
| `download_video`        | `bool` | `True`     | Download a video-only stream                                            |                                                                |
| `download_audio`        | `bool` | `True`     | Download an audio-only stream                                           |                                                                |
| `merge_av`              | `bool` | `False`    | Mux video + audio into one `.mp4` via ffmpeg and delete separate tracks |                                                                |
| `export_transcript_txt` | `bool` | `False`    | Also write transcript to a `.txt` file                                  |                                                                |
| `show_progress`         | `bool` | `True`     | Print step headers and inline download progress bars                    |                                                                |
| `video_resolution`      | `str \ | None`      | `None`                                                                  | Target video resolution (e.g., '1080p'). Falls back to highest |
| `audio_quality`         | `str \ | None`      | `None`                                                                  | Target audio bitrate (e.g., '128kbps'). Falls back to highest  |

## TODO

- [x] Interactive TUI with checkbox menu and keyboard navigation
- [x] CLI mode with `--flag` / `--no-flag` pairs
- [x] Selective downloads (video, audio, merged, metadata, transcript)
- [x] Auto-named output directory from video title
- [x] Default output location consolidated under `output/` folder
- [x] `metadata.json` schema with all scraped fields
- [x] Plain-text transcript export (`.txt`)
- [x] ffmpeg merge for video + audio
- [x] Library mode (`import importlib; yt_cli = importlib.import_module('yt-cli')`)
- [ ] Detect playlist URLs and extract playlist ID
- [ ] Fetch all video URLs from a playlist (via `pytubefix.Playlist`)
- [ ] Loop through videos and call `scrape()` for each
- [ ] Save each video into its own subfolder under `output/`
- [ ] Add `--playlist` flag to CLI mode
- [ ] Add a "Playlist" entry to the interactive TUI menu
- [ ] Show per-video progress and a summary at the end
- [ ] Maintain a local index (e.g. `output/library.json`) tracking all downloaded videos
- [ ] Record video ID, title, download date, and paths for each entry
- [ ] Skip re-downloading a video already present in the index
- [ ] `--list` CLI flag to print all indexed videos
- [ ] `--search <query>` CLI flag to filter indexed videos by title/keyword
- [ ] Expose `list()`, `search()`, and `delete()` methods on `YouTubeScraper` for library use