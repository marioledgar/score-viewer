from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, Callable, Optional

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

from .score_bridge import (  # noqa: E402
    ScoreBridge,
    allowed_extensions_from_options,
    format_file_size,
    prepare_file_uri,
)

PICKER_CSS = """
.score-card {
    background-color: alpha(@card_bg_color, 0.9);
    border: 1px solid alpha(@borders, 0.7);
    border-radius: 12px;
    padding: 10px 12px;
    margin: 4px 12px;
}

.score-title {
    font-weight: 700;
    font-size: 14px;
}

.score-meta {
    font-size: 12px;
    opacity: 0.75;
}

.score-thumb {
    border-radius: 6px;
    background-color: alpha(@window_fg_color, 0.06);
}

.file-row-btn {
    border-radius: 8px;
    padding: 6px 10px;
    border: 1px solid alpha(@borders, 0.45);
    background-color: alpha(@window_fg_color, 0.03);
    transition: background-color 120ms ease, border-color 120ms ease;
}

.file-row-btn:hover {
    background-color: alpha(@window_fg_color, 0.07);
}

.file-row-btn.selected {
    background-color: alpha(#e89b2d, 0.18);
    border-color: #e89b2d;
}

.role-pill {
    font-size: 11px;
    font-weight: 600;
    padding: 2px 7px;
    border-radius: 999px;
    background-color: alpha(@window_fg_color, 0.09);
}

.role-pill.pdf {
    background-color: alpha(#d9534f, 0.18);
    color: #e06c68;
}

.role-pill.audio {
    background-color: alpha(#e89b2d, 0.20);
    color: #d98818;
}

.browse-btn {
    font-weight: 600;
}

.status-bar {
    padding: 8px 14px;
    border-top: 1px solid alpha(@borders, 0.6);
}
"""

MAX_RENDERED_SCORES = 60


def friendly_app_name(app_id: str) -> str:
    if not app_id:
        return "Application"
    clean = app_id.strip().split(".")[-1]
    clean = clean.replace("_", " ").replace("-", " ").strip()
    if not clean:
        return "Application"
    return clean.capitalize()


class ScorePickerWindow(Adw.Window):
    """
    GTK4 + Libadwaita file-picker dialog for Score Viewer.
    Callbacks:
      - on_files_selected(uris: list[str])
      - on_browse_computer()
      - on_cancelled()
    """

    _css_loaded = False

    def __init__(
        self,
        bridge: ScoreBridge,
        app_id: str,
        title: str,
        options: dict[str, Any],
        on_files_selected: Callable[[list[str]], None],
        on_browse_computer: Callable[[], None],
        on_cancelled: Callable[[], None],
        application: Optional[Adw.Application] = None,
    ):
        super().__init__()
        if application is not None:
            self.set_application(application)
        self._ensure_css()

        self.bridge = bridge
        self.app_id = app_id
        self.options = options
        self.multiple = bool(options.get("multiple", False))
        self.allowed_extensions = allowed_extensions_from_options(options)

        self._on_files_selected = on_files_selected
        self._on_browse_computer = on_browse_computer
        self._on_cancelled = on_cancelled

        self._finished = False
        self._preparing = False
        self._search_timer_id: Optional[int] = None
        self._texture_cache: dict[Path, Gdk.Texture] = {}
        self._selected_paths: list[Path] = []
        self._file_buttons: dict[Path, Gtk.Button] = {}
        self._visible_files: list[Path] = []

        self.set_default_size(720, 620)
        self.set_size_request(520, 440)
        self.set_title(title or "Choose a Score")

        self.connect("close-request", self._handle_close_request)

        # Keyboard shortcuts (Esc = cancel, Ctrl+O / Ctrl+B = Browse Computer)
        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.connect("key-pressed", self._handle_key_pressed)
        self.add_controller(key_ctrl)

        toolbar_view = Adw.ToolbarView()
        self.set_content(toolbar_view)

        # --- Top Header Bar ---
        header = Adw.HeaderBar()
        header.set_show_end_title_buttons(False)
        header.set_show_start_title_buttons(False)

        cancel_btn = Gtk.Button(label="Cancel")
        cancel_btn.connect("clicked", lambda *_: self.cancel())
        header.pack_start(cancel_btn)

        app_label = friendly_app_name(app_id)
        accept_label = str(options.get("accept_label") or "").strip() or (
            "Attach Files" if self.multiple else "Attach"
        )
        win_title = Adw.WindowTitle(
            title=title.strip() if title and title.strip() else "Choose a Score",
            subtitle=f"For {app_label}  •  or switch to normal files",
        )
        header.set_title_widget(win_title)

        browse_btn = Gtk.Button()
        browse_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        browse_box.append(Gtk.Image.new_from_icon_name("folder-open-symbolic"))
        browse_box.append(Gtk.Label(label="Browse Computer…"))
        browse_btn.set_child(browse_box)
        browse_btn.add_css_class("browse-btn")
        browse_btn.set_tooltip_text("Open standard GNOME file picker (Ctrl+O)")
        browse_btn.connect("clicked", lambda *_: self.browse_computer())
        header.pack_end(browse_btn)

        toolbar_view.add_top_bar(header)

        # --- Main Content ---
        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        content_box.set_margin_top(10)

        search_bar_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        search_bar_box.set_margin_start(12)
        search_bar_box.set_margin_end(12)

        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_hexpand(True)
        self.search_entry.set_placeholder_text(
            "Search scores… (e.g. composer:Mozart instrument:Bassoon k:191)"
        )
        self.search_entry.connect("search-changed", self._on_search_changed)
        self.search_entry.connect("activate", self._on_search_activate)
        search_bar_box.append(self.search_entry)

        self.pdf_only_btn = Gtk.ToggleButton(label="PDFs only")
        self.pdf_only_btn.set_tooltip_text("Show only PDF files")
        # If the app already restricted to PDFs only, check and lock toggle
        if self.allowed_extensions == {".pdf"}:
            self.pdf_only_btn.set_active(True)
            self.pdf_only_btn.set_sensitive(False)
        else:
            self.pdf_only_btn.set_active(True)
        self.pdf_only_btn.connect("toggled", lambda *_: self._refresh_results())
        search_bar_box.append(self.pdf_only_btn)

        refresh_btn = Gtk.Button.new_from_icon_name("view-refresh-symbolic")
        refresh_btn.set_tooltip_text("Rescan Scores folder")
        refresh_btn.connect("clicked", lambda *_: self._refresh_results(force_refresh=True))
        search_bar_box.append(refresh_btn)

        content_box.append(search_bar_box)

        # Result count / hint bar
        self.count_label = Gtk.Label(xalign=0)
        self.count_label.add_css_class("dim-label")
        self.count_label.add_css_class("caption")
        self.count_label.set_margin_start(14)
        self.count_label.set_margin_end(14)
        content_box.append(self.count_label)

        # Scrollable list
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)

        self.list_box = Gtk.ListBox()
        self.list_box.set_selection_mode(Gtk.SelectionMode.NONE)
        self.list_box.add_css_class("background")
        scrolled.set_child(self.list_box)

        content_box.append(scrolled)
        toolbar_view.set_content(content_box)

        # --- Bottom Action Bar ---
        bottom_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        bottom_box.add_css_class("status-bar")

        left_bottom = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        left_bottom.set_hexpand(True)

        self.selection_label = Gtk.Label(label="Select a score file (double-click to attach)", xalign=0)
        self.selection_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.selection_label.add_css_class("caption")
        left_bottom.append(self.selection_label)

        self.compress_check = Gtk.CheckButton(
            label="Compress large PDFs (> 1.5 MB, for WhatsApp / Email)"
        )
        self.compress_check.set_active(False)
        left_bottom.append(self.compress_check)

        bottom_box.append(left_bottom)

        self.spinner = Gtk.Spinner()
        self.spinner.set_visible(False)
        bottom_box.append(self.spinner)

        self.attach_btn = Gtk.Button(label=accept_label)
        self.attach_btn.add_css_class("suggested-action")
        self.attach_btn.add_css_class("pill")
        self.attach_btn.set_sensitive(False)
        self.attach_btn.connect("clicked", lambda *_: self._confirm_selection())
        bottom_box.append(self.attach_btn)

        toolbar_view.add_bottom_bar(bottom_box)

        # Initial render and focus
        self._refresh_results()
        GLib.idle_add(self._focus_search)

    @classmethod
    def _ensure_css(cls) -> None:
        if cls._css_loaded:
            return
        provider = Gtk.CssProvider()
        provider.load_from_data(PICKER_CSS.encode("utf-8"))
        display = Gdk.Display.get_default()
        if display is not None:
            Gtk.StyleContext.add_provider_for_display(
                display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
        cls._css_loaded = True

    def _focus_search(self) -> bool:
        self.search_entry.grab_focus()
        return False

    def _handle_key_pressed(self, _ctrl, keyval: int, _keycode: int, state: Gdk.ModifierType) -> bool:
        if keyval == Gdk.KEY_Escape:
            self.cancel()
            return True
        if (state & Gdk.ModifierType.CONTROL_MASK) and keyval in (Gdk.KEY_o, Gdk.KEY_O, Gdk.KEY_b, Gdk.KEY_B):
            self.browse_computer()
            return True
        if (state & Gdk.ModifierType.CONTROL_MASK) and keyval in (Gdk.KEY_l, Gdk.KEY_L, Gdk.KEY_k, Gdk.KEY_K):
            self.search_entry.grab_focus()
            return True
        return False

    def _handle_close_request(self, *_args) -> bool:
        if not self._finished:
            self._finished = True
            self._on_cancelled()
        return False

    def cancel(self) -> None:
        if self._finished:
            return
        self._finished = True
        self.close()
        self._on_cancelled()

    def browse_computer(self) -> None:
        if self._finished:
            return
        self._finished = True
        self.set_visible(False)
        self.close()
        self._on_browse_computer()

    def force_close_from_portal(self) -> None:
        if self._finished:
            return
        self._finished = True
        self.close()

    def _on_search_changed(self, _entry) -> None:
        if self._search_timer_id is not None:
            GLib.source_remove(self._search_timer_id)
        self._search_timer_id = GLib.timeout_add(75, self._debounced_refresh)

    def _debounced_refresh(self) -> bool:
        self._search_timer_id = None
        self._refresh_results()
        return False

    def _on_search_activate(self, _entry) -> None:
        if self._selected_paths:
            self._confirm_selection()
        elif self._visible_files:
            self._select_file(self._visible_files[0], toggle=False)
            self._confirm_selection()

    def _get_texture(self, thumb_path: Optional[Path]) -> Optional[Gdk.Texture]:
        if not thumb_path:
            return None
        cached = self._texture_cache.get(thumb_path)
        if cached is not None:
            return cached
        try:
            tex = Gdk.Texture.new_from_filename(str(thumb_path))
            self._texture_cache[thumb_path] = tex
            return tex
        except Exception:
            return None

    def _refresh_results(self, force_refresh: bool = False) -> None:
        query = self.search_entry.get_text()
        pdf_only = self.pdf_only_btn.get_active()
        results = self.bridge.search(
            query=query,
            allowed_extensions=self.allowed_extensions,
            pdf_only=pdf_only,
            force_refresh=force_refresh,
        )

        # Clear existing list children
        while True:
            child = self.list_box.get_first_child()
            if child is None:
                break
            self.list_box.remove(child)

        self._file_buttons.clear()
        self._visible_files.clear()

        total = len(results)
        if total == 0:
            self.count_label.set_text("No matching scores found")
            empty = Adw.StatusPage()
            empty.set_icon_name("system-search-symbolic")
            empty.set_title("No scores match your search")
            empty.set_description(
                "Try another search (e.g. composer:Mozart), uncheck 'PDFs only', or click Browse Computer."
            )
            self.list_box.append(empty)
            return

        shown = results[:MAX_RENDERED_SCORES]
        if total > MAX_RENDERED_SCORES:
            self.count_label.set_text(
                f"Showing {MAX_RENDERED_SCORES} of {total} matching scores — type to narrow down"
            )
        else:
            self.count_label.set_text(f"{total} matching score{'s' if total != 1 else ''}")

        for score in shown:
            card = self._build_score_card(score)
            self.list_box.append(card)

        self._update_selection_ui()

    def _build_score_card(self, score: dict[str, Any]) -> Gtk.Widget:
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.add_css_class("score-card")

        top_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)

        thumb_path = self.bridge.thumbnail_path(score)
        tex = self._get_texture(thumb_path)
        if tex is not None:
            pic = Gtk.Picture.new_for_paintable(tex)
            pic.set_size_request(40, 52)
            pic.set_can_shrink(True)
            pic.set_content_fit(Gtk.ContentFit.COVER)
            pic.add_css_class("score-thumb")
            top_row.append(pic)
        else:
            icon_box = Gtk.Box()
            icon_box.set_size_request(40, 52)
            icon_box.add_css_class("score-thumb")
            icon = Gtk.Image.new_from_icon_name("audio-x-generic-symbolic")
            icon.set_halign(Gtk.Align.CENTER)
            icon.set_valign(Gtk.Align.CENTER)
            icon.set_hexpand(True)
            icon_box.append(icon)
            top_row.append(icon_box)

        info_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        info_col.set_hexpand(True)

        title_lbl = Gtk.Label(label=score.get("title") or "Untitled", xalign=0)
        title_lbl.add_css_class("score-title")
        title_lbl.set_ellipsize(Pango.EllipsizeMode.END)
        info_col.append(title_lbl)

        meta_parts: list[str] = []
        if score.get("composer"):
            meta_parts.append(str(score["composer"]))
        catalog = score.get("catalog")
        if isinstance(catalog, dict) and (catalog.get("label") or catalog.get("number")):
            cat_str = f"{catalog.get('label', '')} {catalog.get('number', '')}".strip()
            if cat_str:
                meta_parts.append(cat_str)
        elif score.get("opus"):
            meta_parts.append(str(score["opus"]))

        inst = score.get("instrumentation")
        if isinstance(inst, dict) and inst.get("instruments"):
            meta_parts.append(", ".join(inst["instruments"][:4]))
        if score.get("playlists"):
            meta_parts.append("Playlists: " + ", ".join(score["playlists"][:3]))

        if meta_parts:
            meta_lbl = Gtk.Label(label="  •  ".join(meta_parts), xalign=0)
            meta_lbl.add_css_class("score-meta")
            meta_lbl.set_ellipsize(Pango.EllipsizeMode.END)
            info_col.append(meta_lbl)

        top_row.append(info_col)
        outer.append(top_row)

        # File rows
        files_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        for file_entry in score.get("files") or []:
            rel_path = file_entry.get("path")
            if not rel_path:
                continue
            try:
                full_path = self.bridge.resolve_file_path(rel_path)
            except PermissionError:
                continue
            if not full_path.exists():
                continue

            self._visible_files.append(full_path)

            btn = Gtk.Button()
            btn.add_css_class("flat")
            btn.add_css_class("file-row-btn")
            if full_path in self._selected_paths:
                btn.add_css_class("selected")

            row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

            role_text = (file_entry.get("label") or file_entry.get("role") or "file").strip()
            ext = (file_entry.get("ext") or full_path.suffix).lower()
            pill = Gtk.Label(label=role_text)
            pill.add_css_class("role-pill")
            if ext == ".pdf":
                pill.add_css_class("pdf")
            elif file_entry.get("role") == "audio":
                pill.add_css_class("audio")
            row_box.append(pill)

            name_lbl = Gtk.Label(label=file_entry.get("name") or full_path.name, xalign=0)
            name_lbl.set_hexpand(True)
            name_lbl.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
            row_box.append(name_lbl)

            try:
                size_bytes = full_path.stat().st_size
                size_str = format_file_size(size_bytes)
                if ext == ".pdf" and size_bytes > 15 * 1024 * 1024:
                    size_str += " (large)"
                size_lbl = Gtk.Label(label=size_str)
                size_lbl.add_css_class("dim-label")
                size_lbl.add_css_class("caption")
                row_box.append(size_lbl)
            except OSError:
                pass

            btn.set_child(row_box)
            btn.connect("clicked", lambda _b, p=full_path: self._on_file_clicked(p))

            # Double-click immediately selects and attaches
            dbl = Gtk.GestureClick()
            dbl.set_button(1)
            dbl.connect("pressed", self._on_file_double_click, full_path)
            btn.add_controller(dbl)

            self._file_buttons[full_path] = btn
            files_box.append(btn)

        outer.append(files_box)
        return outer

    def _on_file_clicked(self, path: Path) -> None:
        self._select_file(path, toggle=self.multiple)

    def _on_file_double_click(self, _gesture, n_press: int, _x: float, _y: float, path: Path) -> None:
        if n_press == 2:
            self._select_file(path, toggle=False)
            self._confirm_selection()

    def _select_file(self, path: Path, toggle: bool = False) -> None:
        if toggle:
            if path in self._selected_paths:
                self._selected_paths.remove(path)
            else:
                self._selected_paths.append(path)
        else:
            self._selected_paths = [path]
        self._update_selection_ui()

    def _update_selection_ui(self) -> None:
        for p, btn in self._file_buttons.items():
            if p in self._selected_paths:
                btn.add_css_class("selected")
            else:
                btn.remove_css_class("selected")

        count = len(self._selected_paths)
        self.attach_btn.set_sensitive(count > 0 and not self._preparing)

        if count == 0:
            self.selection_label.set_text("Select a score file (double-click to attach)")
        elif count == 1:
            p = self._selected_paths[0]
            try:
                sz = format_file_size(p.stat().st_size)
                self.selection_label.set_text(f"Selected: {p.name} ({sz})")
            except OSError:
                self.selection_label.set_text(f"Selected: {p.name}")
        else:
            self.selection_label.set_text(f"Selected {count} files")

        base_accept = str(self.options.get("accept_label") or "").strip() or (
            "Attach Files" if self.multiple else "Attach"
        )
        self.attach_btn.set_label(f"{base_accept} ({count})" if count > 1 else base_accept)

    def _confirm_selection(self) -> None:
        if self._finished or self._preparing or not self._selected_paths:
            return

        selected = list(self._selected_paths)
        compress = self.compress_check.get_active()
        needs_bg = compress and any(
            p.suffix.lower() == ".pdf" and p.exists() and p.stat().st_size > 1_500_000
            for p in selected
        )

        if not needs_bg:
            try:
                uris = [prepare_file_uri(p, compress_pdf=False) for p in selected]
            except Exception as exc:
                self.selection_label.set_text(f"Error: {exc}")
                return
            self._finished = True
            self.close()
            self._on_files_selected(uris)
            return

        self._preparing = True
        self.attach_btn.set_sensitive(False)
        self.spinner.set_visible(True)
        self.spinner.start()
        self.selection_label.set_text("Compressing PDF for sharing…")

        def worker() -> None:
            try:
                uris = [prepare_file_uri(p, compress_pdf=True) for p in selected]
                GLib.idle_add(self._finish_async_prepare, uris, None)
            except Exception as exc:
                GLib.idle_add(self._finish_async_prepare, None, str(exc))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_async_prepare(self, uris: Optional[list[str]], error: Optional[str]) -> bool:
        self._preparing = False
        self.spinner.stop()
        self.spinner.set_visible(False)

        if error or not uris:
            self.selection_label.set_text(f"Error: {error or 'Could not prepare file'}")
            self._update_selection_ui()
            return False

        if not self._finished:
            self._finished = True
            self.close()
            self._on_files_selected(uris)
        return False
