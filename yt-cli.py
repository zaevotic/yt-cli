import os
import json
import re
from datetime import datetime
from pathlib import Path
import subprocess
import sys

try:
    from pytubefix import YouTube
    from youtube_transcript_api import YouTubeTranscriptApi
except ImportError as e:
    print(f"Missing dependency: {e}")
    print("Run: pip install -r requirements.txt")
    exit(1)


class YouTubeScraper:
    def __init__(self):
        pass

    def extract_video_id(self, url):
        # Extract video ID from various YouTube URL formats.
        patterns = [
            r'(?:v=|\/)([0-9A-Za-z_-]{11}).*',
            r'(?:embed\/)([0-9A-Za-z_-]{11})',
            r'(?:youtu\.be\/)([0-9A-Za-z_-]{11})'
        ]
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        return None

    def get_basic_info(self, yt_object):
        # Extract basic metadata from YouTube object, handling missing/inaccessible fields gracefully
        def safe_get(attr, default=None):
            try:
                value = getattr(yt_object, attr)
                return value if value is not None else default
            except Exception:
                return default

        title = safe_get('title')
        author = safe_get('author')
        channel_id = safe_get('channel_id')
        publish_date = safe_get('publish_date')
        if publish_date:
            try:
                publish_date_iso = publish_date.isoformat()
            except Exception:
                publish_date_iso = None
        else:
            publish_date_iso = None
        length_seconds = safe_get('length')
        views = safe_get('views')
        description = safe_get('description')
        rating = safe_get('rating')
        keywords = safe_get('keywords')
        thumbnail_url = safe_get('thumbnail_url')
        age_restricted = safe_get('age_restricted')
        video_id = safe_get('video_id')
        scraped_at = datetime.now().isoformat()

        return {
            'title': title,
            'author': author,
            'channel_id': channel_id,
            'publish_date': publish_date_iso,
            'length_seconds': length_seconds,
            'views': views,
            'description': description,
            'rating': rating,
            'keywords': keywords,
            'thumbnail_url': thumbnail_url,
            'age_restricted': age_restricted,
            'video_id': video_id,
            'scraped_at': scraped_at
        }


    def get_transcript(self, video_id):
        # Fetch video transcript.
        try:
            # youtube-transcript-api v1.x: instantiate and call .fetch()
            api = YouTubeTranscriptApi()
            fetched = api.fetch(video_id)
            transcript_list = fetched.to_raw_data()  # list of {text, start, duration}
            return {
                'available': True,
                'segments': transcript_list,
            }
        except Exception as e:
            print(f"Transcript error: {e}")
            return {
                'available': False,
                'error': str(e),
                'segments': [],
            }

    def list_video_streams(self, yt_object):
        # Return all available video-only MP4 streams, highest resolution first.
        return list(
            yt_object.streams
            .filter(only_video=True, file_extension='mp4')
            .order_by('resolution').desc()
        )

    def list_audio_streams(self, yt_object):
        # Return all available audio-only streams, highest quality first.
        streams = list(
            yt_object.streams
            .filter(only_audio=True, file_extension='mp4')
            .order_by('abr').desc()
        )
        if not streams:
            streams = list(
                yt_object.streams
                .filter(only_audio=True, file_extension='webm')
                .order_by('abr').desc()
            )
        return streams

    def download_video_stream(self, yt_object, output_dir, resolution=None):
        # Download a video-only stream (highest resolution by default).
        try:
            if resolution:
                stream = (
                    yt_object.streams
                    .filter(only_video=True, file_extension='mp4', resolution=resolution)
                    .first()
                )
                if not stream:
                    print(f"  Resolution {resolution} not found, using highest.")
            else:
                stream = None
            if not stream:
                stream = (
                    yt_object.streams
                    .filter(only_video=True, file_extension='mp4')
                    .order_by('resolution').desc().first()
                )
            if not stream:
                print("No video-only stream available.")
                return {}
            path = stream.download(output_path=output_dir, filename_prefix='video_')
            return {
                'path': path,
                'resolution': stream.resolution,
                'fps': stream.fps,
                'mime_type': stream.mime_type,
                'filesize_bytes': stream.filesize
            }
        except Exception as e:
            print(f"Video download error: {e}")
            return {}

    def download_audio_stream(self, yt_object, output_dir, abr=None):
        # Download an audio-only stream (highest quality by default).
        try:
            stream = None
            if abr:
                stream = yt_object.streams.filter(only_audio=True, abr=abr).first()
                if not stream:
                    print(f"  Audio quality {abr} not found, using highest.")
            if not stream:
                stream = (
                    yt_object.streams
                    .filter(only_audio=True, file_extension='mp4')
                    .order_by('abr').desc().first()
                )
            if not stream:
                stream = (
                    yt_object.streams
                    .filter(only_audio=True, file_extension='webm')
                    .order_by('abr').desc().first()
                )
            if not stream:
                print("No audio-only stream available.")
                return {}
            path = stream.download(output_path=output_dir, filename_prefix='audio_')
            return {
                'path': path,
                'abr': stream.abr,
                'mime_type': stream.mime_type,
                'filesize_bytes': stream.filesize
            }
        except Exception as e:
            print(f"Audio download error: {e}")
            return {}

    def merge_av_streams(self, video_path, audio_path, output_dir, title):
        # Merge separate video and audio files into one .mp4 using ffmpeg.
        safe_title = re.sub(r'[^\w\-_.]', '_', title or 'merged')[:80]
        out_path = os.path.join(output_dir, f"{safe_title}.mp4")
        cmd = [
            'ffmpeg', '-y',
            '-i', video_path,
            '-i', audio_path,
            '-c:v', 'copy', '-c:a', 'aac',
            out_path
        ]
        try:
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return out_path
        except FileNotFoundError:
            print("  ffmpeg not found - keeping separate files instead.")
            return None
        except subprocess.CalledProcessError as e:
            print(f"  ffmpeg merge failed: {e}")
            return None

    def save_transcript_txt(self, transcript_data, output_dir, title):
        # Write the plain-text transcript to a .txt file.
        if not transcript_data.get('available'):
            print("  No transcript available to save.")
            return None
        safe_title = re.sub(r'[^\w\-_.]', '_', title or 'transcript')[:80]
        txt_path = os.path.join(output_dir, f"{safe_title}_transcript.txt")
        with open(txt_path, 'w', encoding='utf-8') as f:
            f.write(' '.join(s['text'] for s in transcript_data['segments']))
        return txt_path

    def scrape(
        self,
        url,
        output_dir=None,
        fetch_info=True,
        fetch_transcript=True,
        download_video=True,
        download_audio=True,
        merge_av=False,
        export_transcript_txt=False,
        show_progress=True,
        video_resolution=None,
        audio_quality=None,
    ):
        # Main scraping function.
        #
        # Parameters
        # ----------
        # url                   : YouTube video URL.
        # output_dir            : Destination folder (auto-generated from title if None).
        # fetch_info            : Scrape basic metadata (always True; mandatory).
        # fetch_transcript      : Fetch closed-caption / auto-generated transcript.
        # download_video        : Download a video-only stream.
        # download_audio        : Download an audio-only stream.
        # merge_av              : Mux video + audio into a single .mp4 via ffmpeg.
        # export_transcript_txt : Save transcript as a plain .txt file as well.
        # show_progress         : Print step headers and inline download progress bars.
        # video_resolution      : e.g. '1080p'. None = highest available.
        # audio_quality         : e.g. '128kbps'. None = highest available.
        video_id = self.extract_video_id(url)
        if not video_id:
            print(f"Invalid YouTube URL: {url}")
            return None

        # Determine what needs the YouTube object
        need_yt = True  # metadata is always fetched

        def _advance(label):
            if show_progress:
                print(f"  {_c(label, DIM + WHITE)}")

        # Load YouTube object
        _advance('Loading video…')
        try:
            cb = _dl_progress_cb if show_progress else None
            yt = YouTube(url, on_progress_callback=cb)
        except Exception as e:
            print(f"Failed to load YouTube video: {e}")
            return None

        # Create output directory
        if output_dir is None:
            title = ''
            try:
                title = yt.title
            except Exception:
                pass
            sub = re.sub(r'[^\w\-_.]', '_', title)[:100] if title else video_id
            output_dir = os.path.join('output', sub)

        Path(output_dir).mkdir(parents=True, exist_ok=True)
        if show_progress:
            print(f"  {_c('→', CYAN)} {_c(output_dir + '/', GRAY)}")

        # Always fetch metadata
        _advance('Fetching metadata…')
        basic_info = self.get_basic_info(yt)

        # Selective fetch / download
        transcript_data = {'available': False, 'segments': []}
        if fetch_transcript:
            _advance('Fetching transcript…')
            transcript_data = self.get_transcript(video_id)

        downloads = {'video': {}, 'audio': {}, 'merged': None}
        if download_video:
            _advance('Downloading video…')
            downloads['video'] = self.download_video_stream(yt, output_dir, resolution=video_resolution)
        if download_audio:
            _advance('Downloading audio…')
            downloads['audio'] = self.download_audio_stream(yt, output_dir, abr=audio_quality)

        # Resolve title for merge / txt filenames
        title = basic_info.get('title') or ''
        if not title:
            try:
                title = yt.title
            except Exception:
                title = video_id

        if merge_av:
            _advance('Merging video + audio…')
            if downloads['video'] and downloads['audio']:
                merged_path = self.merge_av_streams(
                    downloads['video']['path'],
                    downloads['audio']['path'],
                    output_dir,
                    title,
                )
                downloads['merged'] = merged_path
                if merged_path:
                    try:
                        os.remove(downloads['video']['path'])
                        os.remove(downloads['audio']['path'])
                        downloads['video']['path'] = None
                        downloads['audio']['path'] = None
                    except OSError:
                        pass

        if export_transcript_txt and fetch_transcript:
            _advance('Exporting transcript…')
            self.save_transcript_txt(transcript_data, output_dir, title)

        # Compile & save results
        result = {
            'video_id': video_id,
            'source_url': url,
            'basic_info': basic_info,
            'downloads': downloads,
        }
        if fetch_transcript:
            result['transcript'] = transcript_data

        _advance('Saving results…')
        json_path = os.path.join(output_dir, 'metadata.json')
        with open(json_path, 'w', encoding='utf-8') as f:
            json.dump(result, f, indent=2, ensure_ascii=False)

        if show_progress:
            print(f"\n  {_c('✓ Done!', BOLD + GREEN)}\n")
            print(f"  {_c('Output:       ', GRAY)}{_c(output_dir + '/', WHITE)}")
            print(f"  {_c('Metadata:     ', GRAY)}✓")
            print(f"  {_c('Transcript:   ', GRAY)}{'✓' if transcript_data.get('available') else ('✗' if fetch_transcript else '-')}")
            print(f"  {_c('Video stream: ', GRAY)}{'✓' if downloads['video'] else ('✗' if download_video else '-')}")
            print(f"  {_c('Audio stream: ', GRAY)}{'✓' if downloads['audio'] else ('✗' if download_audio else '-')}")
            if merge_av:
                print(f"  {_c('Merged .mp4:  ', GRAY)}{'✓' if downloads.get('merged') else '✗'}")
            print()

        return result


# ─────────────────────────────────────────────
#  Terminal UI helpers
# ─────────────────────────────────────────────

RESET  = '\033[0m'
BOLD   = '\033[1m'
DIM    = '\033[2m'
CYAN   = '\033[96m'
GREEN  = '\033[92m'
YELLOW = '\033[93m'
RED    = '\033[91m'
WHITE  = '\033[97m'
GRAY   = '\033[90m'


def _c(text, *codes):
    return ''.join(codes) + str(text) + RESET


# ─────────────────────────────────────────────
#  Progress bar helpers
# ─────────────────────────────────────────────

def _bar(pct, width=36):
    # Render a block-character progress bar for the given 0-1 fraction.
    filled = int(width * max(0.0, min(1.0, pct)))
    return _c('█' * filled, CYAN + BOLD) + _c('░' * (width - filled), GRAY)


def _step_header(n, total, label):
    # Print a numbered step header with an overall progress bar.
    pct = (n - 1) / max(total, 1)
    tag = _c(f'[{n}/{total}]', BOLD + CYAN)
    print(f"\n  {tag}  {_c(label, BOLD + WHITE)}  {_bar(pct, width=20)}")


def _dl_progress_cb(stream, chunk, bytes_remaining):
    # pytubefix on_progress_callback - draws an inline download progress bar.
    total = stream.filesize or 1
    done  = total - bytes_remaining
    pct   = done / total
    mb_d  = done  / 1_048_576
    mb_t  = total / 1_048_576
    sys.stdout.write(
        f"\r     {_bar(pct, width=30)} {_c(f'{pct*100:5.1f}%', WHITE)}"
        f"  {_c(f'{mb_d:.1f}/{mb_t:.1f} MB', GRAY)}"
    )
    sys.stdout.flush()
    if bytes_remaining == 0:
        sys.stdout.write('\n')
        sys.stdout.flush()


def _banner():
    width = 52
    border = _c('─' * width, CYAN)
    print()
    print(f"  {border}")
    print(f"  {_c('│', CYAN)}  {_c('yt-scrap', BOLD + CYAN)}  {_c('·  YouTube Scraper', DIM + WHITE)}{'':>{width - 33}}{_c('│', CYAN)}")
    print(f"  {border}")
    print()


def _ask(prompt, default=None):
    # Prompt user for a string, returning stripped input.
    placeholder = f"  {_c('default: ' + default, GRAY)}" if default else ''
    try:
        val = input(f"  {_c('▶', CYAN + BOLD)}  {prompt}{placeholder}\n  {_c('›', GRAY)} ").strip()
        return val or default
    except (KeyboardInterrupt, EOFError):
        print()
        return None


_MENU_ITEMS = [
    # (key, label, description)  - metadata is always fetched automatically
    ('1', 'Video only',               'Highest-res video stream, no audio  (.mp4)'),
    ('2', 'Video + Audio (merged)',   'Single muxed file via ffmpeg         (.mp4)'),
    ('3', 'Video + Audio (separate)', 'Two files: video stream + audio stream'),
    ('4', 'Audio only',               'Best-quality audio stream            (.m4a/.webm)'),
    ('5', 'Transcript',               'Captions / auto-subs                 (JSON + .txt)'),
]


def _checkbox_select(items):
    # Full-terminal interactive checkbox list.
    #
    # Keys
    # ----
    # ↑ / k   move up
    # ↓ / j   move down
    # space   toggle current item
    # a       select all
    # c       clear all
    # enter   confirm
    # q / ^C  quit (returns None)
    import sys, termios, tty

    N       = len(items)
    checked = [False] * N
    cursor  = 0
    HINT    = ("  " + _c("↑↓", CYAN) + " move  "
               + _c("space", CYAN) + " toggle  "
               + _c("a", CYAN) + " all  "
               + _c("c", CYAN) + " clear  "
               + _c("enter", CYAN) + " confirm  "
               + _c("q", CYAN) + " quit")

    def _read_key():
        fd  = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            ch = sys.stdin.read(1)
            if ch == '\x1b':
                # read up to 2 more bytes of escape sequence
                ch2 = sys.stdin.read(1)
                ch3 = sys.stdin.read(1)
                return ch + ch2 + ch3
            return ch
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)

    # Total lines we print so we know how far to jump back
    HEADER_LINES = 2           # blank + title
    FOOTER_LINES = 2           # blank + hint
    total_lines  = HEADER_LINES + N + FOOTER_LINES

    def _render(first=False):
        lines = []
        lines.append("")
        lines.append(f"  {_c('What would you like to download?', BOLD + WHITE)}")
        for i, (_, label, desc) in enumerate(items):
            is_cur  = (i == cursor)
            tick    = _c("✓", GREEN + BOLD) if checked[i] else " "
            bracket = f"[{tick}]"
            pointer = _c("▶", CYAN + BOLD) if is_cur else "  "
            lbl     = _c(label, BOLD + WHITE) if is_cur else _c(label, WHITE)
            dsc     = _c(desc,  CYAN)         if is_cur else _c(desc,  GRAY)
            lines.append(f"  {pointer} {bracket}  {lbl:<27}  {dsc}")
        lines.append("")
        lines.append(HINT)

        if not first:
            sys.stdout.write(f"\033[{total_lines}A")  # move up

        for line in lines:
            sys.stdout.write(f"\033[2K\033[1G{line}\n")
        sys.stdout.flush()

    _render(first=True)

    while True:
        key = _read_key()

        if key in ('\x1b[A', 'k', 'K'):      # up
            cursor = (cursor - 1) % N
        elif key in ('\x1b[B', 'j', 'J'):    # down
            cursor = (cursor + 1) % N
        elif key == ' ':                      # toggle
            checked[cursor] = not checked[cursor]
        elif key in ('a', 'A'):              # select all
            checked = [True] * N
        elif key in ('c', 'C'):              # clear all
            checked = [False] * N
        elif key in ('\r', '\n'):            # confirm
            break
        elif key in ('q', 'Q', '\x03'):     # quit / Ctrl-C
            sys.stdout.write('\n')
            sys.stdout.flush()
            return None

        _render()

    sys.stdout.write('\n')
    sys.stdout.flush()
    return {items[i][0] for i in range(N) if checked[i]}


def _resolve_flags(selected_keys):
    # Map selected menu keys to scrape() keyword arguments.
    if not selected_keys:
        return None

    wants_video = bool(selected_keys & {'1', '2', '3'})
    wants_audio = bool(selected_keys & {'2', '3', '4'})
    wants_merge = '2' in selected_keys
    wants_trans = '5' in selected_keys   # key '5' is now Transcript

    return dict(
        download_video=wants_video,
        download_audio=wants_audio,
        merge_av=wants_merge,
        fetch_info=True,          # metadata is always mandatory
        fetch_transcript=wants_trans,
        export_transcript_txt=wants_trans,
    )


def _fmt_duration(seconds):
    if not seconds:
        return ''
    m, s = divmod(int(seconds), 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _fmt_size(b):
    # Format a byte count as a human-readable string.
    if b is None:
        return '?'
    for unit in ('B', 'KB', 'MB', 'GB'):
        if b < 1024:
            return f'{b:.1f} {unit}'
        b /= 1024
    return f'{b:.1f} TB'


def _ask_stream(streams, kind):
    # Display available streams with sizes and return the user's chosen stream.
    print(f"\n  {_c(f'Available {kind} streams:', BOLD + WHITE)}\n")
    for i, s in enumerate(streams):
        if kind == 'video':
            res  = _c(f"{s.resolution or '?':<6}", BOLD + WHITE)
            size = _c(f"{_fmt_size(s.filesize):>9}", WHITE)
            ext  = _c(s.mime_type.split('/')[-1] if s.mime_type else '?', GRAY)
        else:
            res  = _c(f"{s.abr or '?':<8}", BOLD + WHITE)
            size = _c(f"{_fmt_size(s.filesize):>9}", WHITE)
            ext  = _c(s.mime_type.split('/')[-1] if s.mime_type else '?', GRAY)
        default_tag = _c('  ← default', GRAY) if i == 0 else ''
        print(f"  {_c(str(i + 1), CYAN + BOLD)}  {res}  {size}  {ext}{default_tag}")
    print()
    choice = _ask(f'Select quality [1-{len(streams)}, enter for default]', default='1')
    try:
        idx = int(choice) - 1
        return streams[max(0, min(idx, len(streams) - 1))]
    except (ValueError, TypeError):
        return streams[0]


# ─────────────────────────────────────────────
#  Interactive entry-point
# ─────────────────────────────────────────────

def interactive_main():
    api_key = os.environ.get('YOUTUBE_API_KEY')
    scraper  = YouTubeScraper()

    _banner()

    # URL
    url = _ask('YouTube URL')
    if not url:
        print(_c('  Bye.', GRAY))
        return

    video_id = scraper.extract_video_id(url)
    if not video_id:
        print(_c('  ✗  Could not parse a video ID from that URL.', RED))
        return

    # Peek at title / length
    print(f"\n  {_c('Fetching video info…', DIM + CYAN)}")
    try:
        yt_peek = YouTube(url)
        title   = yt_peek.title  or ''
        author  = yt_peek.author or ''
        length  = yt_peek.length or 0
        print(f"\n  {_c('Title :', GRAY)}  {_c(title,  BOLD + WHITE)}")
        print(f"  {_c('Author:', GRAY)}  {_c(author, WHITE)}")
        print(f"  {_c('Length:', GRAY)}  {_c(_fmt_duration(length), WHITE)}")
    except Exception:
        yt_peek = None
        title   = ''
        print(f"  {_c('(Could not fetch preview info)', YELLOW)}")

    # ── Checkbox menu ─────────────────────────
    selected = _checkbox_select(_MENU_ITEMS)
    if selected is None:
        print(_c('  Bye.', GRAY))
        return

    flags = _resolve_flags(selected)
    if flags is None:
        print(_c('  Nothing selected - exiting.', GRAY))
        return

    # ── Stream quality selection ───────────────────────────────────────────
    video_resolution = None
    audio_quality    = None
    if yt_peek:
        if flags.get('download_video'):
            v_streams = scraper.list_video_streams(yt_peek)
            if len(v_streams) > 1:
                print(f"\n  {_c('─' * 48, CYAN)}")
                chosen = _ask_stream(v_streams, 'video')
                if chosen:
                    video_resolution = chosen.resolution
        if flags.get('download_audio'):
            a_streams = scraper.list_audio_streams(yt_peek)
            if len(a_streams) > 1:
                print(f"\n  {_c('─' * 48, CYAN)}")
                chosen = _ask_stream(a_streams, 'audio')
                if chosen:
                    audio_quality = chosen.abr

    # Output directory
    print()
    out_dir = _ask('Output directory  (leave blank for auto)')
    if out_dir == '':
        out_dir = None

    # Go!
    print(f"\n  {_c('─' * 48, CYAN)}")
    scraper.scrape(
        url=url,
        output_dir=out_dir,
        video_resolution=video_resolution,
        audio_quality=audio_quality,
        **flags,
    )


# ─────────────────────────────────────────────
#  CLI entry-point (argparse when URL is given)
# ─────────────────────────────────────────────

def _bool_flag(parser, name, default, help_on, help_off):
    # Add a --name / --no-name pair to *parser*.
    dest = name.replace('-', '_')
    parser.add_argument(f'--{name}',    dest=dest, action='store_true',  default=None, help=help_on)
    parser.add_argument(f'--no-{name}', dest=dest, action='store_false',              help=help_off)
    parser.set_defaults(**{dest: default})


def main():
    import sys, argparse

    # If no arguments, then interactive mode
    if len(sys.argv) == 1:
        interactive_main()
        return

    # Arguments present, so argparse mode
    parser = argparse.ArgumentParser(
        prog='yt-cli.py',
        description='YouTube scraper - run without args for the interactive menu.',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            'Tip: run with no arguments for the interactive menu.\n\n'
            'Examples:\n'
            '  python scraper.py https://youtu.be/XGtWsfnnvh0\n'
            '  python scraper.py <url> --no-video --no-audio   # transcript only\n'
            '  python scraper.py <url> --audio --no-video --no-info --no-transcript\n'
        ),
    )

    parser.add_argument('url',        help='YouTube video URL')
    parser.add_argument('output_dir', nargs='?', default=None,
                        help='Output directory (auto-generated if omitted)')

    _bool_flag(parser, 'transcript', True,  'Fetch transcript/captions (default)',  'Skip transcript')
    _bool_flag(parser, 'video',      True,  'Download video stream (default)',       'Skip video download')
    _bool_flag(parser, 'audio',      True,  'Download audio stream (default)',       'Skip audio download')
    parser.add_argument('--merge',         action='store_true', default=False,
                        help='Merge video+audio into one .mp4 with ffmpeg')
    parser.add_argument('--txt',           action='store_true', default=False,
                        help='Also save transcript as a plain .txt file')
    parser.add_argument('--video-res',     default=None, metavar='RES',
                        help='Video resolution to download, e.g. 1080p (default: highest)')
    parser.add_argument('--audio-quality', default=None, metavar='ABR',
                        help='Audio bitrate to download, e.g. 128kbps (default: highest)')

    args    = parser.parse_args()

    scraper = YouTubeScraper()
    scraper.scrape(
        url=args.url,
        output_dir=args.output_dir,
        fetch_info=True,
        fetch_transcript=args.transcript,
        download_video=args.video,
        download_audio=args.audio,
        merge_av=args.merge,
        export_transcript_txt=args.txt,
        video_resolution=args.video_res,
        audio_quality=args.audio_quality,
    )


if __name__ == '__main__':
    main()
