# vimeo-download

A Python script for creators to bulk-download (backup) all videos from their Vimeo account, including thumbnails, captions, and optional [Jellyfin](https://jellyfin.org/) sidecar files.


## Features

- Downloads the highest-quality MP4 available for each video
- Downloads thumbnails and caption/subtitle tracks (`.vtt`)
- Caches the video index locally so re-runs are fast
- Generates Jellyfin-compatible sidecar files (`.info.json` + matched `.jpg`)
- Generates an optional HTML overview page
- Skippable steps so you can re-run only what you need

## Requirements

```bash
pip install requests PyVimeo
```

## Vimeo API credentials

You need a Vimeo app with a **personal access token** that has `private`, `video_files`, and `download` scopes.

1. Go to [developer.vimeo.com](https://developer.vimeo.com/apps) and create an app
2. Under **Authentication**, generate a personal access token with the required scopes
3. Note the **Client ID**, **Client Secret**, and **Access Token**

## Usage

```
python vimeo-download.py --token TOKEN --client-id ID --client-secret SECRET [options]
```

### Options

| Flag | Default | Description |
|------|---------|-------------|
| `--token` | *(required)* | Vimeo personal access token |
| `--client-id` | *(required)* | Vimeo API client ID |
| `--client-secret` | *(required)* | Vimeo API client secret |
| `--output-folder` | `./downloaded/` | Folder to save all downloaded files |
| `--index-file` | `vimeo-index.json` | Filename for the local video index cache |
| `--skip-videos` | off | Skip downloading video files |
| `--skip-thumbnails` | off | Skip downloading thumbnail images |
| `--skip-captions` | off | Skip downloading caption/subtitle tracks |
| `--jellyfin` | off | Write Jellyfin sidecar files alongside each video |
| `--html` | off | Generate an `index.html` overview of all videos |

## Examples

**Full download — videos, thumbnails, and captions:**
```bash
python vimeo-download.py \
  --token YOUR_TOKEN \
  --client-id YOUR_CLIENT_ID \
  --client-secret YOUR_CLIENT_SECRET
```

**Download to a custom folder:**
```bash
python vimeo-download.py \
  --token YOUR_TOKEN \
  --client-id YOUR_CLIENT_ID \
  --client-secret YOUR_CLIENT_SECRET \
  --output-folder /media/vimeo/
```

**Download with Jellyfin sidecar files:**
```bash
python vimeo-download.py \
  --token YOUR_TOKEN \
  --client-id YOUR_CLIENT_ID \
  --client-secret YOUR_CLIENT_SECRET \
  --jellyfin
```

**Refresh captions only (skip videos and thumbnails):**
```bash
python vimeo-download.py \
  --token YOUR_TOKEN \
  --client-id YOUR_CLIENT_ID \
  --client-secret YOUR_CLIENT_SECRET \
  --skip-videos \
  --skip-thumbnails
```

**Write Jellyfin sidecars from an existing download without re-downloading anything:**
```bash
python vimeo-download.py \
  --token YOUR_TOKEN \
  --client-id YOUR_CLIENT_ID \
  --client-secret YOUR_CLIENT_SECRET \
  --skip-videos \
  --skip-thumbnails \
  --skip-captions \
  --jellyfin
```

**Generate an HTML overview page from an existing download:**
```bash
python vimeo-download.py \
  --token YOUR_TOKEN \
  --client-id YOUR_CLIENT_ID \
  --client-secret YOUR_CLIENT_SECRET \
  --skip-videos \
  --skip-thumbnails \
  --skip-captions \
  --html
```

## Output structure

```
downloaded/
├── vimeo-index.json                    # cached video index (API metadata)
├── 123456789-My_Video_Title.mp4        # video file
├── 123456789-My_Video_Title.jpg        # thumbnail (matched to video filename)
├── 123456789-My_Video_Title.info.json  # Jellyfin metadata sidecar (if --jellyfin)
├── 123456789_en.vtt                    # English captions
├── index.html                          # HTML overview (if --html used)
└── ...
```

## Jellyfin integration

When `--jellyfin` is passed, the script writes a sidecar `.info.json` file per video named to match the `.mp4` file:

- **`.info.json`** — yt-dlp compatible metadata (title, description, duration, upload date, Vimeo URL) that Jellyfin reads automatically
- **`.jpg`** — the thumbnail is always saved with the same base name as the video, so Jellyfin picks it up without a separate scrape

## License

MIT — Copyright 2026 Xlvisuals Limited
