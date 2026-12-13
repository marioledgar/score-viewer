from __future__ import annotations

import logging
import signal
import sys
from typing import Any, Optional

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

from .score_bridge import ScoreBridge, should_offer_score_picker  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [score-viewer-portal] %(levelname)s: %(message)s",
)
logger = logging.getLogger("score_viewer_portal")

PORTAL_BUS_NAME = "org.freedesktop.impl.portal.desktop.scoreviewer"
PORTAL_OBJECT_PATH = "/org/freedesktop/portal/desktop"
FILE_CHOOSER_IFACE = "org.freedesktop.impl.portal.FileChooser"
REQUEST_IFACE = "org.freedesktop.impl.portal.Request"

FALLBACK_BACKENDS = (
    "org.freedesktop.impl.portal.desktop.gnome",
    "org.freedesktop.impl.portal.desktop.gtk",
)

# Max signed 32-bit int milliseconds (~24.8 days), matching xdg-desktop-portal
DBUS_LONG_TIMEOUT_MSEC = 2147483647

FILE_CHOOSER_XML = """
<node>
  <interface name='org.freedesktop.impl.portal.FileChooser'>
    <method name='OpenFile'>
      <arg type='o' name='handle' direction='in'/>
      <arg type='s' name='app_id' direction='in'/>
      <arg type='s' name='parent_window' direction='in'/>
      <arg type='s' name='title' direction='in'/>
      <arg type='a{sv}' name='options' direction='in'/>
      <arg type='u' name='response' direction='out'/>
      <arg type='a{sv}' name='results' direction='out'/>
    </method>
    <method name='SaveFile'>
      <arg type='o' name='handle' direction='in'/>
      <arg type='s' name='app_id' direction='in'/>
      <arg type='s' name='parent_window' direction='in'/>
      <arg type='s' name='title' direction='in'/>
      <arg type='a{sv}' name='options' direction='in'/>
      <arg type='u' name='response' direction='out'/>
      <arg type='a{sv}' name='results' direction='out'/>
    </method>
    <method name='SaveFiles'>
      <arg type='o' name='handle' direction='in'/>
      <arg type='s' name='app_id' direction='in'/>
      <arg type='s' name='parent_window' direction='in'/>
      <arg type='s' name='title' direction='in'/>
      <arg type='a{sv}' name='options' direction='in'/>
      <arg type='u' name='response' direction='out'/>
      <arg type='a{sv}' name='results' direction='out'/>
    </method>
  </interface>
</node>
"""

REQUEST_XML = """
<node>
  <interface name='org.freedesktop.impl.portal.Request'>
    <method name='Close'/>
  </interface>
</node>
"""

_GTK_INITIALIZED = False


def _ensure_gtk() -> Any:
    """
    Initialize GTK4 and Libadwaita lazily on first UI open.
    Keeping GTK uninitialized during D-Bus startup avoids a deadlock with
    xdg-desktop-portal querying Settings while it is still starting up.
    """
    global _GTK_INITIALIZED
    if not _GTK_INITIALIZED:
        gi.require_version("Gtk", "4.0")
        gi.require_version("Adw", "1")
        from gi.repository import Adw, Gtk

        Gtk.init()
        Adw.init()
        _GTK_INITIALIZED = True

    from .picker_window import ScorePickerWindow

    return ScorePickerWindow


class ActiveRequest:
    """Tracks one in-flight FileChooser invocation and its Request handle."""

    def __init__(
        self,
        connection: Gio.DBusConnection,
        handle: str,
        invocation: Gio.DBusMethodInvocation,
    ):
        self.connection = connection
        self.handle = handle
        self.invocation = invocation
        self.reg_id: int = 0
        self.completed = False
        self.forwarded_dest: Optional[str] = None
        self.window: Any = None

    def unregister_request(self) -> None:
        if self.reg_id:
            try:
                self.connection.unregister_object(self.reg_id)
            except Exception:
                pass
            self.reg_id = 0

    def reply(self, response: int, results: Optional[dict[str, GLib.Variant]] = None) -> None:
        if self.completed:
            return
        self.completed = True
        self.unregister_request()
        self.invocation.return_value(GLib.Variant("(ua{sv})", (response, results or {})))

    def reply_variant(self, variant: GLib.Variant) -> None:
        if self.completed:
            return
        self.completed = True
        self.unregister_request()
        self.invocation.return_value(variant)


class ScoreViewerPortalService:
    """Headless D-Bus portal service hosting the Score Viewer file picker with GNOME fallback."""

    def __init__(self) -> None:
        self.loop = GLib.MainLoop()
        self.bridge = ScoreBridge()
        self._bus_owner_id: int = 0
        self._portal_reg_id: int = 0
        self._connection: Optional[Gio.DBusConnection] = None
        self._active_requests: dict[str, ActiveRequest] = {}

        self._file_chooser_iface = Gio.DBusNodeInfo.new_for_xml(FILE_CHOOSER_XML).interfaces[0]
        self._request_iface = Gio.DBusNodeInfo.new_for_xml(REQUEST_XML).interfaces[0]

    def start(self) -> int:
        self._bus_owner_id = Gio.bus_own_name(
            Gio.BusType.SESSION,
            PORTAL_BUS_NAME,
            Gio.BusNameOwnerFlags.ALLOW_REPLACEMENT | Gio.BusNameOwnerFlags.REPLACE,
            self._on_bus_acquired,
            self._on_name_acquired,
            self._on_name_lost,
        )
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, lambda *_: (self.stop(), True)[1])
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, lambda *_: (self.stop(), True)[1])
        try:
            self.loop.run()
        finally:
            self.cleanup()
        return 0

    def stop(self) -> None:
        if self.loop.is_running():
            self.loop.quit()

    def cleanup(self) -> None:
        if self._portal_reg_id and self._connection is not None:
            try:
                self._connection.unregister_object(self._portal_reg_id)
            except Exception:
                pass
            self._portal_reg_id = 0
        if self._bus_owner_id:
            Gio.bus_unown_name(self._bus_owner_id)
            self._bus_owner_id = 0

    def _on_bus_acquired(self, connection: Gio.DBusConnection, _name: str) -> None:
        self._connection = connection
        self._portal_reg_id = connection.register_object(
            PORTAL_OBJECT_PATH,
            self._file_chooser_iface,
            self._on_portal_method_call,
            None,
            None,
        )
        logger.info("Registered %s on %s", FILE_CHOOSER_IFACE, PORTAL_OBJECT_PATH)

    def _on_name_acquired(self, _connection: Gio.DBusConnection, name: str) -> None:
        logger.info("Acquired D-Bus name %s", name)

    def _on_name_lost(self, _connection: Optional[Gio.DBusConnection], name: str) -> None:
        logger.warning("Lost D-Bus name %s; exiting", name)
        self.stop()

    def _on_portal_method_call(
        self,
        connection: Gio.DBusConnection,
        _sender: str,
        _object_path: str,
        _interface_name: str,
        method_name: str,
        parameters: GLib.Variant,
        invocation: Gio.DBusMethodInvocation,
    ) -> None:
        if method_name not in ("OpenFile", "SaveFile", "SaveFiles"):
            invocation.return_dbus_error(
                "org.freedesktop.DBus.Error.UnknownMethod",
                f"Unknown method: {method_name}",
            )
            return

        unpacked = parameters.unpack()
        handle = unpacked[0]
        app_id = unpacked[1]
        title = unpacked[3]
        options: dict[str, Any] = unpacked[4] if len(unpacked) > 4 else {}

        req = ActiveRequest(connection, handle, invocation)
        self._active_requests[handle] = req
        req.reg_id = connection.register_object(
            handle,
            self._request_iface,
            lambda conn, s, p, i, m, params, inv, r=req: self._on_request_method_call(r, m, inv),
            None,
            None,
        )

        if method_name != "OpenFile" or not should_offer_score_picker(options):
            logger.info(
                "Forwarding %s (app_id=%r) directly to fallback portal", method_name, app_id
            )
            self._forward_to_fallback(req, method_name, parameters, backend_index=0)
            return

        logger.info("Opening Score Picker for OpenFile (app_id=%r, title=%r)", app_id, title)
        ScorePickerWindow = _ensure_gtk()
        win = ScorePickerWindow(
            bridge=self.bridge,
            app_id=app_id,
            title=title,
            options=options,
            on_files_selected=lambda uris, r=req: self._finish_with_uris(r, uris),
            on_browse_computer=lambda r=req, p=parameters: self._switch_to_fallback(r, p),
            on_cancelled=lambda r=req: self._cancel_request(r),
        )
        req.window = win
        win.present()

    def _on_request_method_call(
        self,
        req: ActiveRequest,
        method_name: str,
        invocation: Gio.DBusMethodInvocation,
    ) -> None:
        if method_name != "Close":
            invocation.return_dbus_error(
                "org.freedesktop.DBus.Error.UnknownMethod",
                f"Unknown method: {method_name}",
            )
            return

        logger.info("Received Request.Close() for %s", req.handle)
        invocation.return_value(None)

        if req.forwarded_dest and self._connection is not None:
            self._connection.call(
                req.forwarded_dest,
                req.handle,
                REQUEST_IFACE,
                "Close",
                None,
                None,
                Gio.DBusCallFlags.NONE,
                5000,
                None,
                None,
            )

        if req.window is not None:
            req.window.force_close_from_portal()
            req.window = None

        self._active_requests.pop(req.handle, None)
        req.reply(2, {})

    def _finish_with_uris(self, req: ActiveRequest, uris: list[str]) -> None:
        self._active_requests.pop(req.handle, None)
        req.window = None
        logger.info("Returning %d URI(s) from Score Picker", len(uris))
        req.reply(0, {"uris": GLib.Variant("as", uris)})

    def _cancel_request(self, req: ActiveRequest) -> None:
        self._active_requests.pop(req.handle, None)
        req.window = None
        logger.info("Score Picker cancelled for %s", req.handle)
        req.reply(1, {})

    def _switch_to_fallback(self, req: ActiveRequest, parameters: GLib.Variant) -> None:
        req.window = None
        logger.info("User chose 'Browse Computer'; forwarding %s to GNOME portal", req.handle)
        self._forward_to_fallback(req, "OpenFile", parameters, backend_index=0)

    def _forward_to_fallback(
        self,
        req: ActiveRequest,
        method_name: str,
        parameters: GLib.Variant,
        backend_index: int,
    ) -> None:
        if req.completed or self._connection is None:
            return
        if backend_index >= len(FALLBACK_BACKENDS):
            self._active_requests.pop(req.handle, None)
            req.reply(2, {})
            return

        dest = FALLBACK_BACKENDS[backend_index]
        req.forwarded_dest = dest

        def on_reply(conn: Gio.DBusConnection, res: Gio.AsyncResult) -> None:
            if req.completed:
                self._active_requests.pop(req.handle, None)
                return
            try:
                out_variant = conn.call_finish(res)
                self._active_requests.pop(req.handle, None)
                req.reply_variant(out_variant)
            except GLib.Error as err:
                logger.warning("Fallback backend %s failed: %s", dest, err.message)
                if backend_index + 1 < len(FALLBACK_BACKENDS):
                    self._forward_to_fallback(req, method_name, parameters, backend_index + 1)
                else:
                    self._active_requests.pop(req.handle, None)
                    req.reply(2, {})

        self._connection.call(
            dest,
            PORTAL_OBJECT_PATH,
            FILE_CHOOSER_IFACE,
            method_name,
            parameters,
            GLib.VariantType("(ua{sv})"),
            Gio.DBusCallFlags.NONE,
            DBUS_LONG_TIMEOUT_MSEC,
            None,
            on_reply,
        )


def main() -> int:
    return ScoreViewerPortalService().start()


if __name__ == "__main__":
    raise SystemExit(main())
