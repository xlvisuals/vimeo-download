#!/usr/bin/python3
# -*- coding: utf-8 -*-

__copyright__ = "2026, Axel Busch"
__license__ = "MIT <https://spdx.org/licenses/MIT.html>"

import json
import sys, os
import argparse

import requests
import re
import unicodedata
import vimeo


REQUEST_HEADERS = {'User-Agent': "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:151.0) Gecko/20100101 Firefox/151.0"}
INDEX_FILE = "vimeo-index.json"
VIMEO_FIELDS = "name, type, description, status, uri, link, uploader, embed, metadata, created_time, modified_time, release_time, duration, language, privacy, width, height, pictures, texttracks, description, download, files, stats"


def parse_args():
    """
    Parse command-line arguments.

    Credentials (--token, --client-id, --client-secret) are always required.
    By default all download steps run and no HTML index is written.
    Use --skip-* flags to suppress individual steps, or --html to generate
    an index.html overview of everything in the output folder.

    Examples:
        # Full download
        python vimeo-download.py --token T --client-id I --client-secret S

        # Refresh captions only
        python vimeo-download.py --token T --client-id I --client-secret S \\
            --skip-videos --skip-thumbnails

        # Build HTML index from an existing local cache without re-downloading
        python vimeo-download.py --token T --client-id I --client-secret S \\
            --skip-videos --skip-thumbnails --skip-captions --html
    """
    parser = argparse.ArgumentParser(
        description="Download videos, thumbnails, and captions from a Vimeo account.")
    parser.add_argument(
        "--output-folder",
        default="./downloaded/",
        help="Folder to save downloaded files (default: ./downloaded/)"
    )
    parser.add_argument(
        "--index-file",
        default="vimeo-index.json",
        help="Filename for the local video index cache (default: vimeo-index.json)"
    )
    parser.add_argument(
        "--token",
        required=True,
        help="Vimeo private access token (allows download and delete access)"
    )
    parser.add_argument(
        "--client-id",
        required=True,
        help="Vimeo API client ID"
    )
    parser.add_argument(
        "--client-secret",
        required=True,
        help="Vimeo API client secret"
    )
    parser.add_argument(
        "--skip-videos",
        action="store_true",
        help="Skip downloading video files"
    )
    parser.add_argument(
        "--skip-thumbnails",
        action="store_true",
        help="Skip downloading thumbnail images"
    )
    parser.add_argument(
        "--skip-captions",
        action="store_true",
        help="Skip downloading caption/subtitle tracks"
    )
    parser.add_argument(
        "--html",
        action="store_true",
        help="Generate an index.html overview of all videos in the output folder"
    )
    parser.add_argument(
        "--jellyfin",
        action="store_true",
        help="Write Jellyfin sidecar files (.info.json and matched .jpg) alongside each video"
    )
    return parser.parse_args()


def read_file(filename, encoding='utf-8', default=''):
    try:
        data = default
        with open(filename, 'r', encoding=encoding) as fd:
            data = fd.read()
        return data
    except Exception as e:
        sys.stderr.write("Error reading file: {}\n".format(str(e)))
    return default


def write_file(filename, data, encoding='utf-8'):
    try:
        with open(filename, 'w', encoding=encoding) as fd:
            fd.write(data)
        return len(data)
    except Exception as e:
        sys.stderr.write("Error writing file '{}': {}\n".format(filename, str(e)))
    return 0


def normalize_filename(filename, normalize=True, remove_spaces=True, make_lower=False, default="untitled"):
    s = str(filename).strip().replace('*', '')
    if normalize:
        s = ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')
    if remove_spaces:
        s = s.replace(" ", "_")
    basename, extension = os.path.splitext(s)
    basename = re.sub(r'[^a-zA-Z0-9,_!()@#-. ]+', '', basename)  # allow spaces
    s = basename + extension
    if s in {"", ".", ".."}:
        s = default
    if s and make_lower:
        s = s.lower()
    return s


def download_file(url, target_path):
    """Stream a file from url to target_path, printing download progress."""
    with requests.get(url, stream=True, headers=REQUEST_HEADERS) as r:
        r.raise_for_status()
        total_size = int(r.headers.get("content-length", 0))
        downloaded = 0
        with open(target_path, 'wb') as f:
            for chunk in r.iter_content(chunk_size=1024 * 1024):  # 1 MB chunks
                f.write(chunk)
                downloaded += len(chunk)
                if total_size:
                    pct = downloaded / total_size * 100
                    mb_done = downloaded / 1024 / 1024
                    mb_total = total_size / 1024 / 1024
                    print(f"\r    {mb_done:.1f} / {mb_total:.1f} MB ({pct:.0f}%)", end="", flush=True)
                else:
                    print(f"\r    {downloaded / 1024 / 1024:.1f} MB", end="", flush=True)
        print()  # newline after progress line


def vimeo_get(vimeo_client, url, params=None):
    """Wrapper around vimeo_client.get() that handles error responses consistently.

    Exits immediately on 401 (bad credentials). Raises RuntimeError for any
    other non-OK response. Returns the response on success.
    """
    response = vimeo_client.get(url, params or {})
    if response is not None and response.status_code == 401:
        print("Error: Vimeo authentication failed (401). Check your --token, --client-id, and --client-secret.")
        sys.exit(1)
    if response is None or not response.ok:
        raise RuntimeError("Vimeo API request failed ({}): {}".format(
            url, response.status_code if response else "no response"))
    return response


def vimeo_get_index(vimeo_client,
                  fields="name, status, uri, link, embed, duration, language, privacy, width, height, pictures, description",
                  per_page=100,
                  max_pages=0):
    """
    Fetch all videos from the authenticated Vimeo account.
    This can take a long time!
    :return: list of video dicts with the requested fields
    """
    if not vimeo_client:
        raise ValueError("vimeo_client is required")

    current_page = 1
    per_page = max(1, min(100, per_page))  # 100 is max
    max_pages = 0 if max_pages < 0 else max_pages  # 0 for all pages
    all_videos = []
    params = {"fields": fields} if fields else {}

    response = vimeo_get(vimeo_client, 'https://api.vimeo.com/me/videos/?page={}&per_page={}'.format(
        current_page, per_page), params)
    print("  Downloading index page 1")
    json_data = response.json()
    all_videos.extend(json_data['data'])

    if not max_pages or max_pages > 1:
        while json_data["total"] / float(json_data["per_page"] * json_data["page"]) > 1:
            current_page = json_data["page"] + 1
            print(f"  Downloading index page {current_page}")
            try:
                response = vimeo_get(vimeo_client, 'https://api.vimeo.com/me/videos/?page={}&per_page={}'.format(
                    current_page, per_page), params)
            except RuntimeError as e:
                print("  Warning: {}, stopping early".format(e))
                break
            json_data = response.json()
            all_videos.extend(json_data['data'])
            if max_pages and current_page >= max_pages:
                break

    for video in all_videos:
        video["id"] = video["uri"].replace("/videos/", "")

    return all_videos


def vimeo_get_texttracks_by_id(vimeo_client, video_id):
    if vimeo_client and video_id:
        response = vimeo_get(vimeo_client, 'https://api.vimeo.com/videos/{}/texttracks'.format(video_id))
        if response and response.ok:
            return response.json()
    return None


def vimeo_get_database(vimeo_client, target_folder, index_file=INDEX_FILE, cached=False):
    vimeo_json_data = None
    vimeo_data_file = os.path.join(target_folder, index_file)
    if cached and os.path.isfile(vimeo_data_file):
        try:
            print("Reading index from file {}".format(vimeo_data_file))
            data = read_file(vimeo_data_file)
            vimeo_json_data = json.loads(data)
        except Exception as e:
            print("  Error reading index from file: ", e)
    if not vimeo_json_data:
        print("Reading index from vimeo ...")

        vimeo_json_data = vimeo_get_index(vimeo_client, fields=VIMEO_FIELDS, per_page=2, max_pages=2)
        if vimeo_json_data:
            write_file(vimeo_data_file, json.dumps((vimeo_json_data)))
            print("  Wrote index to file {}".format(vimeo_data_file))
    return vimeo_data_file


def video_local_path(video, target_folder):
    """Return the local .mp4 path for a video, falling back to ID-only name."""
    try:
        safe_name = normalize_filename(video.get("name", ""))
        file_name = "{}-{}.mp4".format(video["id"], safe_name)
        file_name = file_name.replace("-_", "-").replace("_-", "-")
    except Exception as e:
        print("  Warning: could not normalise filename for id={}, falling back to id-only: {}".format(video.get("id"), e))
        file_name = "{}.mp4".format(video["id"])
    return os.path.join(target_folder, file_name)


def download_video(video, target_folder):
    """Download the highest-quality MP4 for a video. Returns 'downloaded', 'skipped', or 'error'."""
    file_path = video_local_path(video, target_folder)
    if os.path.isfile(file_path):
        print("  Video exists")
        return "skipped"
    if not video.get("download"):
        print("  Error: no 'download' section")
        return "error"
    best = max(video.get("download"), key=lambda f: f["size"], default=None)
    if not best:
        print("  Error: empty download list")
        return "error"
    print("  Downloading from {}".format(best["link"]))
    download_file(best["link"], file_path)
    print("  Video downloaded")
    return "downloaded"


def download_thumbnail(video, target_folder):
    """Download the widest available thumbnail for a video. Returns 'downloaded', 'skipped', or 'error'."""
    if not video.get("pictures"):
        print("  No pictures")
        return "error"
    picture_path = os.path.splitext(video_local_path(video, target_folder))[0] + ".jpg"
    if os.path.isfile(picture_path):
        print("  Picture exists")
        return "skipped"
    best = max(video.get("pictures", {}).get("sizes", []), key=lambda p: p["width"], default=None)
    if not best:
        return "error"
    download_file(best["link"], picture_path)
    print("  Picture downloaded")
    return "downloaded"


def download_captions(vimeo_client, video, target_folder):
    """Download all caption tracks for a video. Returns (downloaded, skipped) counts."""
    downloaded = skipped = 0
    try:
        if video.get("metadata", {}).get("connections", {}).get("texttracks", {}).get("total", 0) == 0:
            print("  No captions")
            return downloaded, skipped
        texttracks = vimeo_get_texttracks_by_id(vimeo_client, video["id"])
        for track in texttracks["data"]:
            base = os.path.splitext(video_local_path(video, target_folder))[0]
            track_path = "{}_{}.vtt".format(base, track["language"])
            if os.path.isfile(track_path):
                skipped += 1
            else:
                download_file(track["link"], track_path)
                print("  Caption {} downloaded".format(track["language"]))
                downloaded += 1
    except Exception as e:
        print("  Error getting captions: ", e)
    return downloaded, skipped


def write_jellyfin_sidecars(video, target_folder):
    """Write Jellyfin-compatible sidecar files alongside the video file.

    Creates:
      <video_basename>.info.json  — yt-dlp compatible metadata Jellyfin can read
      <video_basename>.jpg        — thumbnail, already named to match by download_thumbnail()

    Returns 'written' or 'skipped' (if the info.json already exists).
    """
    base = os.path.splitext(video_local_path(video, target_folder))[0]
    info_path = base + ".info.json"

    if os.path.isfile(info_path):
        print("  Jellyfin info.json exists")
        return "skipped"

    # Build timestamp from created_time (ISO 8601 → unix epoch)
    timestamp = None
    upload_date = ""
    created_time = video.get("created_time", "")
    if created_time:
        try:
            from datetime import datetime, timezone
            dt = datetime.fromisoformat(created_time)
            timestamp = int(dt.astimezone(timezone.utc).timestamp())
            upload_date = datetime.fromtimestamp(timestamp, tz=timezone.utc).strftime("%Y%m%d")
        except Exception:
            pass

    info = {
        "title": video.get("name", ""),
        "description": video.get("description", ""),
        "duration": video.get("duration"),
        "timestamp": timestamp,
        "upload_date": upload_date,
        "webpage_url": video.get("link", ""),
        "width": video.get("width"),
        "height": video.get("height"),
        "extractor": "vimeo",
        "id": video.get("id", ""),
    }
    write_file(info_path, json.dumps(info, indent=2))
    print("  Jellyfin info.json written")
    return "written"


def vimeo_get_videos(vimeo_client, vimeo_data_file, target_folder,
                     skip_videos=False, skip_thumbnails=False, skip_captions=False,
                     jellyfin=False):
    stats = {"videos": [0, 0], "pictures": [0, 0], "captions": [0, 0], "jellyfin": [0, 0]}  # [written, skipped]

    vimeo_json_data = json.loads(read_file(vimeo_data_file))
    if not vimeo_json_data:
        print("No vimeo data")
        return

    total = len(vimeo_json_data)
    for count, video in enumerate(vimeo_json_data, start=1):
        try:
            print("Processing video {}/{} id={} ({})".format(count, total, video["id"], video.get("name", "")))
            if not skip_videos:
                result = download_video(video, target_folder)
                if result == "downloaded":
                    stats["videos"][0] += 1
                elif result == "skipped":
                    stats["videos"][1] += 1

            if not skip_thumbnails:
                result = download_thumbnail(video, target_folder)
                if result == "downloaded":
                    stats["pictures"][0] += 1
                elif result == "skipped":
                    stats["pictures"][1] += 1

            if not skip_captions:
                dl, sk = download_captions(vimeo_client, video, target_folder)
                stats["captions"][0] += dl
                stats["captions"][1] += sk

            if jellyfin:
                result = write_jellyfin_sidecars(video, target_folder)
                if result == "written":
                    stats["jellyfin"][0] += 1
                else:
                    stats["jellyfin"][1] += 1

        except Exception as e:
            print("  Error processing video {}/{}: {}".format(count, total, e))

    print("")
    print("== Summary ==")
    labels = {"videos": "Videos", "pictures": "Pictures", "captions": "Captions", "jellyfin": "Jellyfin"}
    for key, (dl, sk) in stats.items():
        if key == "jellyfin" and not jellyfin:
            continue
        print("{:<10} {} written, {} skipped".format(labels[key] + ":", dl, sk))


def build_html_overview(vimeo_data_file, target_folder):
    html_lines = []
    vimeo_json_data = json.loads(read_file(vimeo_data_file))
    if vimeo_json_data:
        total = len(vimeo_json_data)
        html_lines.append(
            "<html><head><style>table, th, td { border: 1px solid black; border-collapse: collapse; padding: 5px;}</style><body><table>")
        html_lines.append("<tr> "
                          "<th>No</th>"
                          "<th>Created</th>"
                          "<th>Name / Url</th>"
                          "<th>ID</th>"
                          "<th>Duration</th>"
                          "<th>Size</th>"
                          "<th>Local Video</th>"
                          "</tr>")
        for count, video in enumerate(vimeo_json_data, start=1):
            try:
                created_time = video.get("created_time", "").replace("T", "<br>").replace("+00:00", "")
                vid_id = video["id"]
                name = video.get("name", "")
                height = video.get("height", "")
                width = video.get("width", "")
                duration = video.get("duration", "")
                player_embed_url = video.get("player_embed_url", video.get("link", ""))
                video_file = os.path.basename(video_local_path(video, target_folder))
                thumb_file = os.path.splitext(video_file)[0] + ".jpg"
                print(f"Indexing video {count}/{total} id={vid_id} ({name})")
                html_lines.append(f'<tr> '
                                  f'<td>{count}/{total}</td>'
                                  f'<td>{created_time}</td>'
                                  f'<td>{name}<br><a href="{player_embed_url}">{player_embed_url}</a></td>'
                                  f'<td>{vid_id}</td>'
                                  f'<td>{duration}s</td>'
                                  f'<td>{width}x{height}</td>'
                                  f'<td><a href="{video_file}"><img src="{thumb_file}" alt="{thumb_file}" height="100"></a></td>'
                                  f'</tr>')
            except Exception as e:
                print("  Warning: skipping video {}/{} in HTML overview: {}".format(count, total, e))
        html_lines.append("</table></body></html>")
        filename = os.path.join(target_folder, "index.html")
        write_file(filename, "\n".join(html_lines))


def strip_quotes(value):
    """Strip accidental leading/trailing single or double quotes from a string."""
    return value.strip("'\"")


def run():
    args = parse_args()

    vimeo_client = vimeo.VimeoClient(
        token=strip_quotes(args.token),
        key=strip_quotes(args.client_id),
        secret=strip_quotes(args.client_secret))

    os.makedirs(args.output_folder, exist_ok=True)
    vimeo_data_file = vimeo_get_database(vimeo_client, args.output_folder, args.index_file, cached=True)
    vimeo_get_videos(vimeo_client, vimeo_data_file, args.output_folder,
                     skip_videos=args.skip_videos,
                     skip_thumbnails=args.skip_thumbnails,
                     skip_captions=args.skip_captions,
                     jellyfin=args.jellyfin)
    if args.html:
        build_html_overview(vimeo_data_file, args.output_folder)


if __name__ == '__main__':
    run()
