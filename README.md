# 🎵 Score Viewer — Musical Scores Manager

A local web application to manage, search, and view your musical scores.
Built with FastAPI (Python) and Vanilla JavaScript.

## Features

- **File System Scanning** — Scans a local `Scores/` directory for scores and audio files (`.pdf`, `.xml`, `.musicxml`, `.mxl`, `.mscz`, `.sib`, `.mp3`, `.wav`, `.m4a`, `.ogg`, `.flac`, `.aac`, etc.).
- **Audio Files Upload** — Upload companion audio recordings or backing tracks alongside scores.
- **Smart Metadata** — Reads optional `metadata.json` files with Composer, Title, Type, Period, and Instrumentation.
- **Auto-Organization** — Creates organized folder structures (`Scores/{Composer}/{Title}/`) automatically.
- **Fast Search** — Fuzzy search across all fields, plus field-specific filters (e.g., `composer:Mozart`).
- **Inline PDF Viewer** — Beautiful in-browser PDF viewing powered by pdf.js.
- **Native App Launching** — Open `.mscz`, `.sib`, `.xml` files directly in MuseScore, Sibelius, etc.
- **Multi-File Scores** — Support for full scores + individual parts within a single entry.
- **Practice Sessions** — Time a session, record movement, part, tempo, passage, and notes, then review recent practice for each score.
- **Consistent Text Entry** — Reuse titles, keys, movement names, part labels, editions, and other values already in your library while keeping fields editable.
- **Share PDF by Email** — Send scores directly via email (built-in SMTP) or using your device's native Mail app and share sheet.
- **System File Picker Integration (Ubuntu GNOME)** — Optional XDG Desktop Portal integration so Score Viewer appears when attaching PDFs/scores in Firefox, Gmail, WhatsApp Web, or Thunderbird, with one-click fallback to the standard file dialog.
- **Dark/Light Mode** — Premium glassmorphic UI with theme toggle.
- **Keyboard Shortcuts** — `/` to search, `t` to toggle theme, `n` for new score, `Esc` to close.

## Quick Start

### Prerequisites

- Python 3.10+
- A modern web browser

### Installation

```bash
# Navigate to the project directory
cd score-viewer

# Create a virtual environment
python -m venv venv

# Activate it
# Windows:
venv\Scripts\activate
# macOS/Linux:
source venv/bin/activate

# Install dependencies
pip install -r backend/requirements.txt
```

### Running the Server

```bash
# On Linux/macOS:
./run.sh

# Or manually with uvicorn:
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```

- **On your computer:** Open your browser to **http://localhost:8000**
- **On an iPad / Tablet (same Wi-Fi):** Open Safari to **http://<your-ip>:8000** (e.g., `http://192.168.1.37:8000`)

### Adding Scores

You can add scores in two ways:

1. **Via the UI** — Click **"+ New Score"**, fill in the metadata, upload your files, and submit.
2. **Manually** — Place score folders inside the `Scores/` directory with the following structure:

```
Scores/
└── Mozart, Wolfgang Amadeus/
    └── Concerto in Bb Major, K. 191/
        ├── metadata.json       (optional)
        ├── Full Score.pdf
        ├── Bassoon.pdf
        └── Piano.pdf
```

Then click the **Rescan** button in the header to refresh.

### `metadata.json` Format

```json
{
  "title": "Concerto in Bb Major, K. 191",
  "composer": "Wolfgang Amadeus Mozart",
  "type": "Concerto",
  "period": "Classical",
  "year": "1774",
  "catalog": { "label": "K.", "number": "191" },
  "opus": "",
  "number_of_movements": 3,
  "movements": [
    { "number": 1, "title": "Allegro", "tempo": "Allegro", "key": "B-flat major" }
  ],
  "playlists": ["Concertos", "Auditions"],
  "instrumentation": {
    "category": "accompanied",
    "instruments": ["Bassoon", "Piano"]
  },
  "files": [
    { "name": "Full Score.pdf", "role": "score" },
    { "name": "Bassoon.pdf", "role": "part", "label": "Bassoon" },
    { "name": "Piano.pdf", "role": "part", "label": "Piano Reduction" }
  ]
}
```

All fields are optional. If `metadata.json` is missing, the app uses the folder name as the title.

## Search Syntax

| Query | What it does |
|-------|-------------|
| `mozart` | Fuzzy search across all fields |
| `composer:Mozart` | Filter by composer |
| `type:Sonata` | Filter by type |
| `period:Romantic` | Filter by period |
| `year:1774` | Filter by year |
| `catalog:191`, `k:191`, `bwv:1068`, `rv:488` | Filter by catalog/opus number |
| `instrument:Bassoon` | Filter by instrument |
| `playlist:Auditions` | Filter by playlist/folder |
| `movement:Allegro` | Filter by movement title/tempo/key |
| `composer:Bach fugue` | Combined: filter by Bach + search "fugue" |

## Keyboard Shortcuts

| Key | Action |
|-----|--------|
| `/` | Focus search bar |
| `t` | Toggle dark/light mode |
| `n` | New score |
| `Esc` | Close viewer / modal / clear search |
| `←` / `→` | Navigate PDF pages (when viewer is open) |
| `o` | Open score in external app (when viewer is open) |
| `e` / `s` | Share PDF by email (when viewer is open) |

## Sharing PDF by Email

Score Viewer provides flexible options to share sheet music:

1. **Direct Email (SMTP)**:
   - Click the **Share** button in the PDF viewer toolbar or beside any PDF in the score details modal.
   - Configure your email provider (built-in presets for **Gmail**, **Outlook / Microsoft 365**, **iCloud**, **Yahoo**, or **Custom SMTP**).
   - Enter the recipient email, customize the subject/message, and send!
   - You can also configure SMTP via environment variables: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`.

2. **Native Device Share (iPad / iPhone / Mac / Android)**:
   - On tablets and mobile devices, click **Share via Device** to open the system share sheet (Mail, AirDrop, Messages) with the PDF attached.

3. **Mail Client (`mailto:`)**:
   - Opens your default email application with prefilled subject, message, and links.

## Ubuntu File Picker Integration (XDG Desktop Portal)

When attaching or uploading files from apps like Firefox (WhatsApp Web, Gmail) or Thunderbird on Ubuntu GNOME, Score Viewer can act as a smart file-picker option alongside the standard Ubuntu file chooser:

- **Enable:** `./portal/install_portal.sh --install`
- **Check status:** `./portal/install_portal.sh --status`
- **Disable / revert:** `./portal/install_portal.sh --uninstall`

### How it behaves

- When an app asks for PDFs, audio, or general files, Score Viewer's native GTK4/Libadwaita picker opens with instant search (`composer:Mozart`, `instrument:Bassoon`, `k:191`, etc.), part selection, optional **PDF compression** (> 1.5 MB) for WhatsApp/email limits, and a **Browse Computer…** button (`Ctrl+O` / `Ctrl+B`) to switch to the regular GNOME file window.
- Image-only uploads, folder pickers, and Save dialogs automatically pass straight through to the regular GNOME picker.
- Works whether or not the Score Viewer web server is currently running (uses the running server at `http://127.0.0.1:8000` when available, or scans `Scores/` directly).
- Installs only into user directories (`~/.config/` and `~/.local/share/`); no `sudo` or system files are modified.

## Tech Stack

- **Backend:** Python 3, FastAPI, Uvicorn, PyMuPDF
- **Frontend:** Vanilla JavaScript (ES Modules), HTML5, CSS3
- **PDF Rendering:** pdf.js (loaded via CDN)
- **Linux File Picker Portal:** GTK4, Libadwaita, XDG Desktop Portal (GDBus)

## License

MIT
