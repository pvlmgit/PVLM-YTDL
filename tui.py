#!/usr/bin/env python3
"""PVLM YouTube Downloader — Progressive Command Deck TUI."""

import json
import os
import re
import shutil
import sys
import threading
import time
from pathlib import Path

# Enable ANSI / TrueColor escape sequences on Windows
if sys.platform == "win32":
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)
    except Exception:
        pass

try:
    import yt_dlp
except ImportError:
    print("Error: yt-dlp is not installed. Run: pip install -r requirements.txt")
    sys.exit(1)


def fg(r, g, b):
    return f"\033[38;2;{r};{g};{b}m"


def bg(r, g, b):
    return f"\033[48;2;{r};{g};{b}m"


RESET = "\033[0m"
BOLD = "\033[1m"
C_TEXT = fg(240, 242, 245)       # #F0F2F5
C_SEC = fg(156, 163, 175)        # #9CA3AF
C_MUTED = fg(107, 114, 128)      # #6B7280
C_BORDER = fg(75, 85, 99)        # Crisp deck border
C_ACCENT = fg(229, 57, 53)       # #E53935
C_GREEN = fg(34, 197, 94)        # #22C55E
C_AMBER = fg(234, 179, 8)        # #EAB308
C_RED = fg(239, 68, 68)          # #EF4444
BG_ACCENT = bg(229, 57, 53)
BG_PILL = bg(31, 35, 42)
BG_GREEN = bg(20, 48, 32)
BG_RED = bg(54, 22, 22)

CLEAR_LINE = "\033[2K\r"
HIDE_CURSOR = "\033[?25l"
SHOW_CURSOR = "\033[?25h"

APP_DIR = os.path.dirname(os.path.abspath(__file__))
HISTORY_FILE = os.path.join(APP_DIR, "download_history.json")
def get_downloads_root():
    if os.path.exists("/data/data/com.termux") or os.environ.get("TERMUX_VERSION"):
        for candidate in (
            "/sdcard/Download",
            "/storage/emulated/0/Download",
            os.path.expanduser("~/storage/downloads"),
        ):
            if os.path.isdir(candidate):
                return candidate
    return os.path.join(os.path.expanduser("~"), "Downloads")


DOWNLOADS_ROOT = get_downloads_root()
MAIN_DIR = os.path.join(DOWNLOADS_ROOT, "PVLM YouTube Downloader")

MAX_W = 78
ANSI_RE = re.compile(r"(\033\[[0-9;]*m)")
STEPS = ["1. URL", "2. Video or Playlist", "3. Format & Quality", "4. Download"]


def get_w():
    cols = shutil.get_terminal_size((90, 24)).columns
    return min(MAX_W, max(36, cols - 2))


def get_inner():
    return get_w() - 4


def margin():
    cols = shutil.get_terminal_size((90, 24)).columns
    return " " * max(1, (cols - get_w()) // 2)


def vlen(s):
    return len(ANSI_RE.sub("", s))


def fit_ansi(s, width):
    """Clip ANSI-styled text strictly to `width` visible chars and pad to exact `width`."""
    if vlen(s) <= width:
        return s + (" " * (width - vlen(s)))
    tokens = ANSI_RE.split(s)
    out = []
    remaining = max(0, width - 1)
    for tok in tokens:
        if ANSI_RE.fullmatch(tok):
            out.append(tok)
        else:
            if remaining <= 0:
                continue
            if len(tok) <= remaining:
                out.append(tok)
                remaining -= len(tok)
            else:
                out.append(tok[:remaining])
                remaining = 0
    out.append(f"…{RESET}")
    return "".join(out)


def trunc(s, width):
    if len(s) <= width:
        return s
    return s[: max(0, width - 1)] + "…"


def clear_screen():
    sys.stdout.write("\033[2J\033[H")
    sys.stdout.flush()


def render_logo():
    w = get_w()
    logo_lines = [
        f"{C_ACCENT}{BOLD}█▀█  █ █  █    █▄ ▄█{RESET}",
        f"{C_ACCENT}{BOLD}█▀▀  █ █  █    █ ▀ █{RESET}",
        f"{C_ACCENT}{BOLD}▀     ▀   ▀▀▀  ▀   ▀{RESET}",
    ]
    sub = f"{BOLD}{C_TEXT}PVLM YouTube Downloader{RESET}  {C_MUTED}•  by Prince Vic Lacson Mayordo{RESET}"
    print()
    for line in logo_lines:
        pad_left = " " * max(0, (w - vlen(line)) // 2)
        print(f"{margin()}{pad_left}{line}")
    print()
    pad_sub = " " * max(0, (w - vlen(sub)) // 2)
    print(f"{margin()}{pad_sub}{sub}")
    print()


def deck_top(playlist_on=False):
    w = get_w()
    tag_color = f"{BG_GREEN}{C_GREEN}" if playlist_on else f"{BG_PILL}{C_MUTED}"
    pl_txt = ("PL:ON " if playlist_on else "PL:OFF") if w < 54 else ("PLAYLIST: ON " if playlist_on else "PLAYLIST: OFF")
    tag = f"{tag_color} {pl_txt} {RESET}"
    title_txt = "PVLM YTDL" if w < 54 else "PVLM YouTube Downloader"
    left = f"═ {BG_ACCENT}{BOLD}{C_TEXT} {title_txt} {RESET}{C_BORDER} "
    right = f" {tag}{C_BORDER} ═"
    fill = max(0, w - 2 - vlen(left) - vlen(right))
    print(f"{margin()}{C_BORDER}╔{left}{'═' * fill}{right}╗{RESET}")


def deck_row(content=""):
    print(f"{margin()}{C_BORDER}║{RESET} {fit_ansi(content, get_inner())} {C_BORDER}║{RESET}")


def deck_kv(prefix, value, style=""):
    """Render a label + value inside the deck, wrapping long values onto next lines."""
    p_len = vlen(prefix)
    avail = max(10, get_inner() - p_len)
    text = str(value)
    chunks = [text[i : i + avail] for i in range(0, max(1, len(text)), avail)]
    deck_row(f"{prefix}{style}{chunks[0]}{RESET}")
    indent = " " * p_len
    for chunk in chunks[1:]:
        deck_row(f"{indent}{style}{chunk}{RESET}")


def deck_sep():
    print(f"{margin()}{C_BORDER}╟{'─' * (get_w() - 2)}╢{RESET}")


def deck_bottom():
    print(f"{margin()}{C_BORDER}╚{'═' * (get_w() - 2)}╝{RESET}")


def deck_steps_bottom(active_idx, guide_text):
    """Close the deck cleanly without extra step-bar/guide clutter."""
    deck_bottom()


def render_footer(hint="[←/→] Move  [Enter] Confirm  [Esc/Ctrl+C] Exit  •  pvlm.site"):
    w = get_w()
    h = trunc(hint, w)
    print()
    pad_left = " " * max(0, (w - len(h)) // 2)
    print(f"{margin()}{pad_left}{C_MUTED}{h}{RESET}")
    print()


def format_choices(options, active_idx):
    parts = []
    for i, (text, _) in enumerate(options):
        if i == active_idx:
            parts.append(f"{C_ACCENT}{BOLD}❯{RESET} {BG_ACCENT}{BOLD}{C_TEXT} {text} {RESET}")
        else:
            parts.append(f"  {BG_PILL}{C_SEC} {text} {RESET}")
    return " ".join(parts)


def save_history_entry(title, fmt_label, status, count=1):
    history = []
    try:
        if os.path.exists(HISTORY_FILE):
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    history = data
    except Exception:
        pass
    history.insert(0, {
        "title": title,
        "format": fmt_label,
        "status": status,
        "count": count,
        "time": time.strftime("%Y-%m-%d %H:%M"),
    })
    try:
        with open(HISTORY_FILE, "w", encoding="utf-8") as f:
            json.dump(history[:50], f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def read_key():
    if sys.platform == "win32":
        import msvcrt
        ch = msvcrt.getwch()
        if ch in ("\x00", "\xe0"):
            ext = msvcrt.getwch()
            return {"H": "UP", "P": "DOWN", "K": "LEFT", "M": "RIGHT"}.get(ext, "")
        if ch == "\r":
            return "ENTER"
        if ch in ("\x08", "\x7f"):
            return "BACKSPACE"
        if ch == "\x03":
            raise KeyboardInterrupt
        if ch == "\x1b":
            return "ESC"
        if ch == " ":
            return "SPACE"
        return ch
    else:
        import termios
        import tty
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            ch = sys.stdin.read(1)
            if ch == "\x03":
                raise KeyboardInterrupt
            if ch == "\x1b":
                ch2 = sys.stdin.read(1)
                if ch2 == "[":
                    ch3 = sys.stdin.read(1)
                    return {"A": "UP", "B": "DOWN", "D": "LEFT", "C": "RIGHT"}.get(ch3, "ESC")
                return "ESC"
            if ch in ("\r", "\n"):
                return "ENTER"
            if ch in ("\x08", "\x7f"):
                return "BACKSPACE"
            if ch == " ":
                return "SPACE"
            return ch
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)


def format_duration(seconds):
    if not seconds:
        return "0:00"
    seconds = int(seconds)
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def format_bytes(b):
    if not b:
        return "0 B"
    for unit in ("B", "KiB", "MiB", "GiB"):
        if b < 1024:
            return f"{b:.1f} {unit}" if unit != "B" else f"{int(b)} B"
        b /= 1024
    return f"{b:.1f} TiB"


def read_url_in_box(clear_first=True):
    """Read URL inside the Step 1 border, wrapping onto next lines so all text is visible."""
    prefix = f"{C_ACCENT}{BOLD}Step 1{RESET} {C_ACCENT}❯{RESET} {C_TEXT}YouTube URL:{RESET} "
    prefix_vis = len("Step 1 ❯ YouTube URL: ")
    max_w = max(10, get_inner() - prefix_vis)
    indent = " " * prefix_vis
    buf = ""
    m = margin()
    prev_lines = 0

    while True:
        chunks = [buf[i : i + max_w] for i in range(0, max(1, len(buf)), max_w)]
        if clear_first and prev_lines == 0:
            clear_screen()
            render_logo()
        elif prev_lines > 0:
            sys.stdout.write(f"\033[{prev_lines}A\r\033[J")

        deck_top(playlist_on=False)
        deck_row("")
        deck_row(f"{prefix}{C_TEXT}{chunks[0]}{RESET}")
        for c in chunks[1:]:
            deck_row(f"{indent}{C_TEXT}{c}{RESET}")
        deck_row("")
        deck_bottom()

        # Total lines printed by this box: top(1) + blank(1) + len(chunks) + blank(1) + bottom(1)
        total_box_lines = 4 + len(chunks)
        prev_lines = total_box_lines

        # Position cursor at the end of the last chunk (2 lines above bottom: blank + bottom)
        last_chunk = chunks[-1]
        cursor_col = len(m) + 2 + prefix_vis + len(last_chunk) + 1
        sys.stdout.write(f"\033[3A\033[{cursor_col}G")
        sys.stdout.flush()

        key = read_key()
        if key == "ENTER":
            sys.stdout.write("\033[3B\r")
            sys.stdout.flush()
            return buf.strip()
        elif key == "BACKSPACE":
            buf = buf[:-1]
        elif key == "ESC":
            raise KeyboardInterrupt
        elif key == "SPACE":
            buf += " "
        elif len(key) == 1 and ord(key) >= 32:
            buf += key


def render_start_screen():
    """Step 1: Ultra-minimal startup screen — only logo, Step 1, and URL input inside border."""
    clear_screen()
    render_logo()
    deck_top(playlist_on=False)
    deck_row("")
    deck_row(f"{C_ACCENT}{BOLD}Step 1{RESET} {C_ACCENT}❯{RESET} {C_TEXT}YouTube URL:{RESET}")
    deck_row("")
    deck_bottom()


def choose_inline(render_fn, options, default_idx=0):
    """Full-deck redraw selector with ❯ arrow."""
    idx = default_idx
    sys.stdout.write(HIDE_CURSOR)
    try:
        while True:
            render_fn(idx)
            key = read_key()
            if key in ("LEFT", "UP", "h", "k"):
                idx = (idx - 1) % len(options)
            elif key in ("RIGHT", "DOWN", "l", "j", "SPACE"):
                idx = (idx + 1) % len(options)
            elif key == "ENTER":
                return options[idx][1], options[idx][0]
            elif key in ("ESC", "q"):
                raise KeyboardInterrupt
    finally:
        sys.stdout.write(SHOW_CURSOR)
        sys.stdout.flush()


def select_playlist_items(url, pl_title, entries):
    """Full-deck redraw playlist checklist with ❯ arrow and [✓] checkmarks."""
    selected = [False] * len(entries)
    cursor = 0
    window = min(6, len(entries))
    offset = 0

    sys.stdout.write(HIDE_CURSOR)
    try:
        while True:
            if cursor < offset:
                offset = cursor
            elif cursor >= offset + window:
                offset = cursor - window + 1

            clear_screen()
            render_logo()
            deck_top(playlist_on=True)
            deck_row("")
            deck_kv(f"{C_GREEN}✓ Step 1{RESET}  {C_MUTED}YouTube URL:{RESET}  ", url, C_TEXT)
            deck_row("")
            deck_kv(f"{C_GREEN}✓ Step 2{RESET}  {C_MUTED}Playlist:{RESET}     ", f"{pl_title} ({len(entries)} videos)", f"{BOLD}{C_TEXT}")
            deck_row("")
            deck_sep()
            deck_row("")

            for row_idx in range(window):
                i = offset + row_idx
                if i < len(entries):
                    v = entries[i]
                    mark = f"{C_GREEN}[✓]{RESET}" if selected[i] else f"{C_MUTED}[ ]{RESET}"
                    ptr = f"{C_ACCENT}{BOLD}❯{RESET}" if i == cursor else " "
                    dur = format_duration(v.get("duration"))
                    vtitle = trunc(v.get("title") or "Untitled", max(10, get_inner() - 20))
                    tc = f"{BOLD}{C_TEXT}" if i == cursor else C_SEC
                    deck_row(f"{ptr} {mark} {C_MUTED}{i+1:>2}.{RESET} {tc}{vtitle}{RESET} {C_MUTED}({dur}){RESET}")
                else:
                    deck_row("")

            deck_row("")
            deck_row(f"{C_ACCENT}{BOLD}Step 3{RESET}    {C_TEXT}Selected: {C_GREEN}{sum(selected)}{C_MUTED}/{len(entries)} videos{RESET}")
            deck_row("")
            deck_steps_bottom(2, "Use ↑/↓ to move, Space to toggle, a for all, n for none, Enter to confirm")
            render_footer("[↑/↓] Move  [Space] Toggle  [a] All  [n] None  [Enter] Confirm")

            key = read_key()
            if key in ("UP", "k"):
                cursor = (cursor - 1) % len(entries)
            elif key in ("DOWN", "j"):
                cursor = (cursor + 1) % len(entries)
            elif key == "SPACE":
                selected[cursor] = not selected[cursor]
            elif key in ("a", "A"):
                selected = [True] * len(entries)
            elif key in ("n", "N"):
                selected = [False] * len(entries)
            elif key == "ENTER":
                chosen = [entries[i] for i, ok in enumerate(selected) if ok]
                if chosen:
                    return chosen
            elif key in ("ESC", "q"):
                raise KeyboardInterrupt
    finally:
        sys.stdout.write(SHOW_CURSOR)
        sys.stdout.flush()


class Spinner:
    def __init__(self, message):
        self.message = message
        self.running = False
        self.thread = None

    def __enter__(self):
        self.running = True
        self.thread = threading.Thread(target=self._spin, daemon=True)
        self.thread.start()
        return self

    def _spin(self):
        frames = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]
        i = 0
        sys.stdout.write(HIDE_CURSOR)
        m = margin()
        while self.running:
            sys.stdout.write(f"{CLEAR_LINE}{m}  {C_ACCENT}{frames[i % len(frames)]}{RESET} {C_SEC}{self.message}{RESET}")
            sys.stdout.flush()
            i += 1
            time.sleep(0.08)

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.running = False
        if self.thread:
            self.thread.join(timeout=0.5)
        sys.stdout.write(CLEAR_LINE + SHOW_CURSOR)
        sys.stdout.flush()


class QuietLogger:
    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass


def fetch_info(url, playlist_on):
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "logger": QuietLogger(),
        "js_runtimes": {"node": {}},
        "remote_components": ["ejs:github"],
        "noplaylist": not playlist_on,
        "extract_flat": "in_playlist" if playlist_on else False,
    }
    with Spinner("Fetching info from YouTube..."):
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            return ydl.extract_info(url, download=False)


def draw_download_header(url, title_text, mode_label, sub_label, sub_val_label, dest, playlist_on, finished=False):
    """Render the static top half of the Command Deck for download."""
    clear_screen()
    render_logo()
    deck_top(playlist_on=playlist_on)
    deck_row("")
    deck_kv(f"{C_GREEN}✓ Step 1{RESET}  {C_MUTED}YouTube URL:{RESET}  ", url, C_TEXT)
    deck_row("")
    deck_kv(f"{C_GREEN}✓ Step 2{RESET}  {C_MUTED}Title:{RESET}        ", title_text, f"{BOLD}{C_TEXT}")
    deck_row("")
    deck_row(f"{C_GREEN}✓ Step 3{RESET}  {C_MUTED}Mode:{RESET}         {C_TEXT}{mode_label}{RESET}")
    deck_row("")
    deck_row(f"{C_GREEN}✓ Step 4{RESET}  {C_MUTED}{sub_label}{RESET}      {C_TEXT}{sub_val_label}{RESET}")
    deck_row("")
    step5_tag = f"{C_GREEN}✓ Step 5{RESET}" if finished else f"{C_ACCENT}{BOLD}Step 5{RESET}  "
    deck_kv(f"{step5_tag}  {C_MUTED}Save to:{RESET}      ", dest, C_SEC)
    deck_row("")
    deck_sep()
    deck_row("")


def download_items(url, title_text, items, mode, mode_label, quality, audio_format, playlist_on):
    total_items = len(items)
    completed = 0
    failed = []
    sub_label = "Format:" if mode == "audio" else "Quality:"
    sub_val_label = audio_format.upper() if mode == "audio" else f"{quality}p"
    fmt_label = f"{sub_val_label} {mode_label}"
    dest = MAIN_DIR
    Path(dest).mkdir(parents=True, exist_ok=True)
    m = margin()

    # Draw the layout ONCE; completed items stream in below the separator
    draw_download_header(url, title_text, mode_label, sub_label, sub_val_label, dest, playlist_on)

    last_draw = [0.0]

    for idx, item in enumerate(items, 1):
        title = item.get("title") or "Video"
        item_url = item.get("webpage_url") or item.get("url")
        if item_url and not item_url.startswith("http"):
            item_url = f"https://www.youtube.com/watch?v={item_url}"

        outtmpl = os.path.join(dest, "%(title)s.%(ext)s")

        if mode == "audio":
            ydl_opts = {
                "format": "bestaudio[protocol^=http]/bestaudio/best",
                "outtmpl": outtmpl,
                "quiet": True,
                "no_warnings": True,
                "noprogress": True,
                "logger": QuietLogger(),
                "js_runtimes": {"node": {}},
                "remote_components": ["ejs:github"],
                "postprocessors": [{
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": audio_format,
                    "preferredquality": "192",
                }],
            }
        else:
            fmt = f"bestvideo[height<={quality}][ext=mp4][protocol^=http]+bestaudio[ext=m4a][protocol^=http]/bestvideo[height<={quality}][protocol^=http]+bestaudio[protocol^=http]/best[height<={quality}]"
            ydl_opts = {
                "format": fmt,
                "outtmpl": outtmpl,
                "merge_output_format": "mp4",
                "quiet": True,
                "no_warnings": True,
                "noprogress": True,
                "logger": QuietLogger(),
                "js_runtimes": {"node": {}},
                "remote_components": ["ejs:github"],
            }

        def write_progress(line_text):
            # Progress line is 3 lines above cursor: progress(1) + blank(1) + bottom(1) = 3
            sys.stdout.write(
                f"\033[3A\r{m}{C_BORDER}║{RESET} {fit_ansi(line_text, get_inner())} {C_BORDER}║{RESET}\033[3B\r"
            )
            sys.stdout.flush()

        prefix = f"[{idx}/{total_items}] " if total_items > 1 else ""
        init_bar = f"{C_BORDER}{'░' * 22}{RESET}"
        deck_row(f"  {C_MUTED}{prefix}[{init_bar}] 0.0% • Starting...{RESET}")
        deck_row("")
        deck_bottom()

        def progress_hook(d):
            now = time.monotonic()
            if d["status"] == "downloading":
                if now - last_draw[0] < 0.12:
                    return
                last_draw[0] = now
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                downloaded = d.get("downloaded_bytes") or 0
                pct = (downloaded / total * 100) if total else 0
                bar_len = 22
                filled = int(bar_len * pct / 100)
                bar = f"{C_ACCENT}{'█' * filled}{C_BORDER}{'░' * (bar_len - filled)}{RESET}"
                speed = format_bytes(d.get("speed")) + "/s" if d.get("speed") else "--"
                eta = f"{int(d['eta'])}s" if d.get("eta") is not None else "--"
                write_progress(
                    f"  {C_MUTED}{prefix}[{bar}] {C_TEXT}{pct:5.1f}%{RESET} {C_MUTED}• {speed} • ETA {eta}{RESET}"
                )
            elif d["status"] == "finished":
                bar = f"{C_GREEN}{'█' * 22}{RESET}"
                write_progress(
                    f"  {C_MUTED}{prefix}[{bar}] {C_GREEN}100.0%{RESET} {C_MUTED}• Finalizing...{RESET}"
                )

        ydl_opts["progress_hooks"] = [progress_hook]

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([item_url])
            sys.stdout.write("\033[3A\r\033[J")
            sys.stdout.flush()
            deck_kv(f"  {BG_GREEN}{C_GREEN} ✓ DONE {RESET} ", title, C_TEXT)
            completed += 1
        except Exception as e:
            sys.stdout.write("\033[3A\r\033[J")
            sys.stdout.flush()
            err_msg = str(e).splitlines()[0] if str(e) else "Download error"
            deck_kv(f"  {BG_RED}{C_RED} ✗ FAIL {RESET} ", f"{title} — {err_msg}", C_RED)
            failed.append((title, err_msg))

    if total_items == 1:
        save_history_entry(items[0].get("title") or "Video", fmt_label, "done" if not failed else "error", 1)
    else:
        st = "done" if not failed else ("partial" if completed > 0 else "error")
        save_history_entry(f"Playlist ({completed}/{total_items})", fmt_label, st, total_items)

    summary_line = (
        f"  {C_AMBER}{completed}/{total_items} succeeded, {len(failed)} failed{RESET}"
        if failed
        else f"  {C_GREEN}✓ All {completed} download(s) complete!{RESET}"
    )
    deck_row("")
    deck_row(summary_line)
    deck_row("")
    deck_bottom()
    render_footer("Download complete  •  Paste next URL or [Esc/Ctrl+C] Exit  •  pvlm.site")


def main():
    initial_url = sys.argv[1] if len(sys.argv) > 1 else None
    after_download = False

    while True:
        if initial_url:
            url = initial_url
            initial_url = None
        else:
            try:
                url = read_url_in_box(clear_first=not after_download)
            except EOFError:
                break
        after_download = False

        if not url:
            continue

        # Step 2: Single Video or Playlist
        type_opts = [("Single Video", False), ("Playlist", True)]
        default_pl = 1 if "list=" in url else 0

        def render_type(idx):
            clear_screen()
            render_logo()
            deck_top(playlist_on=type_opts[idx][1])
            deck_row("")
            deck_kv(f"{C_GREEN}✓ Step 1{RESET}  {C_MUTED}YouTube URL:{RESET}  ", url, C_TEXT)
            deck_row("")
            deck_row(f"{C_ACCENT}{BOLD}Step 2{RESET}    {C_TEXT}Type:{RESET}         {format_choices(type_opts, idx)}")
            deck_row("")
            deck_steps_bottom(1, "Use ← / → to choose Single Video or Playlist, then press Enter")
            render_footer("[←/→] Switch Choice  [Enter] Fetch Info  [Esc] Exit")

        playlist_on, _ = choose_inline(render_type, type_opts, default_pl)

        try:
            print()
            info = fetch_info(url, playlist_on)
        except Exception as e:
            clear_screen()
            render_logo()
            deck_top(playlist_on=playlist_on)
            deck_row("")
            deck_row(f"{C_RED}✗ {str(e)}{RESET}")
            deck_row("")
            deck_steps_bottom(1, "Could not fetch URL — check the link and try again")
            render_footer("Press Enter to retry or 'q' to quit")
            again = input(f"{margin()}{C_ACCENT}❯{RESET} {BOLD}{C_TEXT}Retry?{RESET} {C_MUTED}({C_GREEN}Enter{C_MUTED}/{C_RED}q{C_MUTED}):{RESET} ").strip().lower()
            if again == "q":
                break
            continue

        # Step 3a: Playlist selection if applicable
        if playlist_on and "entries" in info and info["entries"]:
            entries = [e for e in info["entries"] if e]
            pl_title = info.get("title") or "Playlist"
            items = select_playlist_items(url, pl_title, entries)
            title_text = f"{pl_title} ({len(items)} selected)"
        else:
            title = info.get("title") or "Untitled"
            dur = format_duration(info.get("duration"))
            items = [{"title": title, "webpage_url": info.get("webpage_url") or url}]
            title_text = f"{title} ({dur})"

        # Step 3b: Mode choice
        mode_opts = [("Video (MP4)", "video"), ("Audio Only", "audio")]

        def render_mode(idx):
            clear_screen()
            render_logo()
            deck_top(playlist_on=playlist_on)
            deck_row("")
            deck_kv(f"{C_GREEN}✓ Step 1{RESET}  {C_MUTED}YouTube URL:{RESET}  ", url, C_TEXT)
            deck_row("")
            deck_kv(f"{C_GREEN}✓ Step 2{RESET}  {C_MUTED}Title:{RESET}        ", title_text, f"{BOLD}{C_TEXT}")
            deck_row("")
            deck_row(f"{C_ACCENT}{BOLD}Step 3{RESET}    {C_TEXT}Mode:{RESET}         {format_choices(mode_opts, idx)}")
            deck_row("")
            deck_steps_bottom(2, "Use ← / → to choose Video (MP4) or Audio Only, then press Enter")
            render_footer("[←/→] Switch Mode  [Enter] Next  [Esc] Exit")

        mode, mode_label = choose_inline(render_mode, mode_opts, 0)

        # Step 3c: Quality or Audio Format choice
        if mode == "video":
            sub_opts = [("1080p", "1080"), ("720p", "720"), ("480p", "480"), ("360p", "360")]
            sub_label = "Quality:"
            sub_guide = "Use ← / → to choose Video Quality, then press Enter to download"
        else:
            sub_opts = [("MP3", "mp3"), ("M4A", "m4a"), ("WAV", "wav"), ("FLAC", "flac")]
            sub_label = "Format: "
            sub_guide = "Use ← / → to choose Audio Format, then press Enter to download"

        def render_sub(idx):
            clear_screen()
            render_logo()
            deck_top(playlist_on=playlist_on)
            deck_row("")
            deck_kv(f"{C_GREEN}✓ Step 1{RESET}  {C_MUTED}YouTube URL:{RESET}  ", url, C_TEXT)
            deck_row("")
            deck_kv(f"{C_GREEN}✓ Step 2{RESET}  {C_MUTED}Title:{RESET}        ", title_text, f"{BOLD}{C_TEXT}")
            deck_row("")
            deck_row(f"{C_GREEN}✓ Step 3{RESET}  {C_MUTED}Mode:{RESET}         {C_GREEN}✓ {mode_label}{RESET}")
            deck_row("")
            deck_row(f"{C_ACCENT}{BOLD}Step 4{RESET}    {C_TEXT}{sub_label}{RESET}      {format_choices(sub_opts, idx)}")
            deck_row("")
            deck_steps_bottom(2, sub_guide)
            render_footer("[←/→] Switch Option  [Enter] Start Download  [Esc] Exit")

        sub_val, _ = choose_inline(render_sub, sub_opts, 1 if mode == "video" else 0)
        quality = sub_val if mode == "video" else "720"
        audio_format = sub_val if mode == "audio" else "mp3"

        # Step 5: Download
        download_items(url, title_text, items, mode, mode_label, quality, audio_format, playlist_on)
        after_download = True


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.stdout.write(SHOW_CURSOR + f"\n\n{margin()}{C_MUTED}Cancelled.{RESET}\n")
        sys.stdout.flush()
        sys.exit(0)
