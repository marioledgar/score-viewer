from __future__ import annotations

import fnmatch
import hashlib
import json
import mimetypes
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Iterable, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.config import (  # noqa: E402
    AUDIO_EXTENSIONS,
    SCORES_BASE_PATH,
    SCORE_EXTENSIONS,
    SUPPORTED_EXTENSIONS,
    THUMBNAIL_FILENAME,
)
from backend.scanner import scan_scores  # noqa: E402
from backend.search import search_scores  # noqa: E402

SERVER_URL = "http://127.0.0.1:8000"
VENV_PYTHON = REPO_ROOT / "venv" / "bin" / "python"
PICKER_TMP_DIR = Path.home() / ".cache" / "score-viewer" / "picker-tmp"

# Map common MIME types to extensions we support in Score Viewer
MIME_TO_EXTENSIONS: dict[str, set[str]] = {
    "application/pdf": {".pdf"},
    "application/x-pdf": {".pdf"},
    "application/xml": {".xml", ".musicxml"},
    "text/xml": {".xml", ".musicxml"},
    "application/vnd.recordare.musicxml+xml": {".musicxml", ".xml"},
    "application/vnd.recordare.musicxml": {".mxl"},
    "application/x-musescore": {".mscz"},
    "application/x-musescore+xml": {".mscx"},
    "audio/mpeg": {".mp3"},
    "audio/mp3": {".mp3"},
    "audio/wav": {".wav"},
    "audio/x-wav": {".wav"},
    "audio/mp4": {".m4a", ".aac"},
    "audio/m4a": {".m4a"},
    "audio/ogg": {".ogg"},
    "audio/flac": {".flac"},
    "audio/aac": {".aac"},
    "audio/aiff": {".aiff"},
    "audio/x-ms-wma": {".wma"},
}


def _pattern_matches_supported(rule_type: int, pattern: str) -> set[str]:
    """Return the subset of SUPPORTED_EXTENSIONS matched by a portal filter rule."""
    pat = (pattern or "").strip().lower()
    if not pat:
        return set()

    # rule_type == 0: glob pattern (e.g. "*.pdf", "*")
    if rule_type == 0:
        if pat in {"*", "*.*"}:
            return set(SUPPORTED_EXTENSIONS)
        matched: set[str] = set()
        for ext in SUPPORTED_EXTENSIONS:
            sample_name = f"score{ext}"
            if fnmatch.fnmatch(sample_name, pat) or fnmatch.fnmatch(ext, pat):
                matched.add(ext)
        return matched

    # rule_type == 1: MIME type (e.g. "application/pdf", "audio/*", "*/*")
    if rule_type == 1:
        if pat in {"*/*", "application/octet-stream"}:
            return set(SUPPORTED_EXTENSIONS)
        if pat == "audio/*":
            return set(AUDIO_EXTENSIONS)
        if pat in MIME_TO_EXTENSIONS:
            return set(MIME_TO_EXTENSIONS[pat])
        # Fallback to mimetypes lookup for all supported extensions
        matched = set()
        for ext in SUPPORTED_EXTENSIONS:
            guessed, _ = mimetypes.guess_type(f"score{ext}")
            if guessed and fnmatch.fnmatch(guessed.lower(), pat):
                matched.add(ext)
        return matched

    return set()


def allowed_extensions_from_options(options: dict[str, Any]) -> Optional[set[str]]:
    """
    Inspect XDG FileChooser options['filters'] (or 'current_filter').
    Returns:
      - None if no filters restrict the selection (all files accepted)
      - set[str] of matching SUPPORTED_EXTENSIONS (empty set if filters exclude all score/audio files)
    """
    filters = options.get("filters")
    if not filters:
        current = options.get("current_filter")
        if current:
            filters = [current]
        else:
            return None

    matched_exts: set[str] = set()
    for f_entry in filters:
        if not isinstance(f_entry, (list, tuple)) or len(f_entry) < 2:
            continue
        rules = f_entry[1]
        for rule in rules:
            if not isinstance(rule, (list, tuple)) or len(rule) < 2:
                continue
            rule_type, pattern = int(rule[0]), str(rule[1])
            matched_exts.update(_pattern_matches_supported(rule_type, pattern))

    if matched_exts == set(SUPPORTED_EXTENSIONS):
        return None
    return matched_exts


def should_offer_score_picker(options: dict[str, Any]) -> bool:
    """
    Decide whether this OpenFile request could reasonably want a musical score.
    Bypasses folder pickers and image/video/non-score pickers directly to GNOME Files.
    """
    if options.get("directory"):
        return False

    allowed = allowed_extensions_from_options(options)
    if allowed is None:
        return True
    return len(allowed) > 0


def format_file_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    if size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.0f} KB"
    return f"{size_bytes / (1024 * 1024):.1f} MB"


class ScoreBridge:
    """Fetches, caches, searches, and prepares score files for the portal picker."""

    def __init__(self, scores_base_path: Path = SCORES_BASE_PATH, server_url: str = SERVER_URL):
        self.scores_base_path = scores_base_path
        self.server_url = server_url.rstrip("/")
        self._scores_cache: Optional[list[dict[str, Any]]] = None
        self._last_loaded: float = 0.0

    def load_scores(self, force_refresh: bool = False) -> list[dict[str, Any]]:
        now = time.monotonic()
        if not force_refresh and self._scores_cache is not None and (now - self._last_loaded) < 15.0:
            return self._scores_cache

        # Prefer running Score Viewer server if available (instant in-memory list)
        try:
            req = urllib.request.Request(f"{self.server_url}/api/scores", method="GET")
            with urllib.request.urlopen(req, timeout=0.35) as resp:
                if resp.status == 200:
                    data = json.loads(resp.read().decode("utf-8"))
                    if isinstance(data, list):
                        self._scores_cache = data
                        self._last_loaded = now
                        return data
        except (urllib.error.URLError, TimeoutError, ValueError, OSError):
            pass

        # Fallback: scan filesystem directly
        scores = scan_scores(self.scores_base_path)
        self._scores_cache = scores
        self._last_loaded = now
        return scores

    def search(
        self,
        query: str = "",
        allowed_extensions: Optional[set[str]] = None,
        pdf_only: bool = False,
        force_refresh: bool = False,
    ) -> list[dict[str, Any]]:
        scores = self.load_scores(force_refresh=force_refresh)
        if query and query.strip():
            scores = search_scores(scores, query)

        effective_exts: Optional[set[str]] = allowed_extensions
        if pdf_only:
            effective_exts = {".pdf"} if effective_exts is None else (effective_exts & {".pdf"})

        if effective_exts is None:
            return scores

        filtered: list[dict[str, Any]] = []
        for score in scores:
            matching_files = [
                f for f in (score.get("files") or [])
                if (f.get("ext") or Path(f.get("name", "")).suffix).lower() in effective_exts
            ]
            if matching_files:
                copy_score = dict(score)
                copy_score["files"] = matching_files
                filtered.append(copy_score)
        return filtered

    def resolve_file_path(self, relative_path: str) -> Path:
        clean_path = relative_path.lstrip("/\\")
        full_path = (self.scores_base_path / clean_path).resolve()
        if not full_path.is_relative_to(self.scores_base_path.resolve()):
            raise PermissionError("Invalid file path outside scores library")
        return full_path

    def thumbnail_path(self, score: dict[str, Any]) -> Optional[Path]:
        if not score.get("has_thumbnail"):
            return None
        folder = score.get("folder") or ""
        thumb = (self.scores_base_path / folder / THUMBNAIL_FILENAME).resolve()
        if thumb.exists() and thumb.is_file():
            return thumb
        return None


def prune_temp_files(max_age_seconds: int = 86400) -> None:
    if not PICKER_TMP_DIR.exists():
        return
    cutoff = time.time() - max_age_seconds
    for item in PICKER_TMP_DIR.iterdir():
        try:
            if item.stat().st_mtime < cutoff:
                if item.is_dir():
                    for sub in item.rglob("*"):
                        if sub.is_file():
                            sub.unlink(missing_ok=True)
                    for sub in sorted(item.rglob("*"), reverse=True):
                        if sub.is_dir():
                            sub.rmdir()
                    item.rmdir()
                else:
                    item.unlink(missing_ok=True)
        except OSError:
            pass


def _compress_pdf_bytes(pdf_path: Path, max_target_mb: float = 17.5) -> Optional[bytes]:
    """Compress PDF bytes using PyMuPDF, falling back to repo venv if needed."""
    try:
        from backend.email_service import compress_pdf_for_email
        return compress_pdf_for_email(pdf_path, max_target_mb=max_target_mb)
    except ImportError:
        pass

    if not VENV_PYTHON.exists():
        return None

    script = (
        "import sys; from pathlib import Path; "
        "from backend.email_service import compress_pdf_for_email; "
        "data = compress_pdf_for_email(Path(sys.argv[1]), max_target_mb=float(sys.argv[2])); "
        "Path(sys.argv[3]).write_bytes(data)"
    )
    PICKER_TMP_DIR.mkdir(parents=True, exist_ok=True)
    probe_out = PICKER_TMP_DIR / f".probe_{int(time.time() * 1000)}.pdf"
    try:
        subprocess.run(
            [str(VENV_PYTHON), "-c", script, str(pdf_path), str(max_target_mb), str(probe_out)],
            cwd=str(REPO_ROOT),
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            timeout=60,
        )
        if probe_out.exists():
            return probe_out.read_bytes()
    except Exception:
        return None
    finally:
        probe_out.unlink(missing_ok=True)
    return None


def prepare_file_uri(file_path: Path, compress_pdf: bool = False) -> str:
    """
    Return a file:// URI for the selected file.
    If compress_pdf is True and the PDF is > 1.5 MB, writes a smaller copy
    into ~/.cache/score-viewer/picker-tmp/ preserving the original filename.
    """
    resolved = file_path.resolve()
    if not resolved.exists() or not resolved.is_file():
        raise FileNotFoundError(f"File not found: {resolved}")

    if not compress_pdf or resolved.suffix.lower() != ".pdf":
        return resolved.as_uri()

    orig_size = resolved.stat().st_size
    if orig_size <= 1_500_000:
        return resolved.as_uri()

    prune_temp_files()
    compressed = _compress_pdf_bytes(resolved)
    if not compressed or len(compressed) >= orig_size:
        return resolved.as_uri()

    key = hashlib.sha256(f"{resolved}:{resolved.stat().st_mtime_ns}".encode("utf-8")).hexdigest()[:12]
    target_dir = PICKER_TMP_DIR / key
    target_dir.mkdir(parents=True, exist_ok=True)
    target_path = target_dir / resolved.name
    target_path.write_bytes(compressed)
    return target_path.as_uri()
