# PVLM YouTube Downloader

Download YouTube videos (**1080p, 720p, 480p, 360p MP4**) and audio (**MP3, M4A, WAV, FLAC**), including playlists, locally on your own device.

Website: [ytdl.pvlm.site](https://ytdl.pvlm.site)

---

## Quick Start (NPX)

### Terminal UI
```bash
npx pvlmytdl
```

### Browser Web UI (`http://localhost:5000`)
```bash
npx pvlmytdl-web
```

### Global Install (NPM)
```bash
npm install -g pvlmytdl pvlmytdl-web
pvlmytdl
pvlmytdl-web
```

---

## Requirements

- **Windows / macOS / Linux:** Node.js 18+, Python 3, FFmpeg
- **Android (Termux):**
  ```bash
  pkg update -y && pkg install -y nodejs && npx pvlmytdl
  ```
  *(Python, FFmpeg, and `/sdcard/Download/PVLM YouTube Downloader` storage permissions are set up automatically.)*

---

## Run from Source

```bash
pip install -r requirements.txt
python app.py       # Web UI (http://localhost:5000)
python tui.py       # Terminal UI
```

---

## Project Files

- `tui.py` - Interactive Terminal UI
- `app.py` - Flask Web UI server
- `bin/cli.js` - `pvlmytdl` npm CLI entry point
- `packages/pvlmytdl-web/` - `pvlmytdl-web` npm wrapper
- `templates/index.html` - Local Web UI
- `website/` - Static landing & guide page (`ytdl.pvlm.site`)

---

## Created by

**Prince Vic Lacson Mayordo**
[pvlm.site](https://pvlm.site)
