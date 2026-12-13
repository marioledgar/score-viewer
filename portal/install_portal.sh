#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
RUNNER="$SCRIPT_DIR/run-portal.sh"

PORTAL_DIR="$HOME/.local/share/score-viewer/portals"
DBUS_SERVICE_DIR="$HOME/.local/share/dbus-1/services"
SYSTEMD_USER_DIR="$HOME/.config/systemd/user"
XDG_DROPIN_DIR="$SYSTEMD_USER_DIR/xdg-desktop-portal.service.d"
PORTALS_CONF_DIR="$HOME/.config/xdg-desktop-portal"

BUS_NAME="org.freedesktop.impl.portal.desktop.scoreviewer"
DBUS_SERVICE_FILE="$DBUS_SERVICE_DIR/${BUS_NAME}.service"
SYSTEMD_SERVICE_FILE="$SYSTEMD_USER_DIR/score-viewer-portal.service"
XDG_DROPIN_FILE="$XDG_DROPIN_DIR/scoreviewer.conf"
PORTALS_CONF_FILE="$PORTALS_CONF_DIR/portals.conf"
PORTALS_CONF_BACKUP="$PORTALS_CONF_DIR/portals.conf.pre-scoreviewer.bak"

install_portal() {
    chmod +x "$RUNNER"

    mkdir -p "$PORTAL_DIR" "$DBUS_SERVICE_DIR" "$SYSTEMD_USER_DIR" "$XDG_DROPIN_DIR" "$PORTALS_CONF_DIR"

    # Symlink all system .portal files so gnome, gtk, gnome-keyring, etc. remain available
    for f in /usr/share/xdg-desktop-portal/portals/*.portal; do
        [ -e "$f" ] || continue
        ln -sf "$f" "$PORTAL_DIR/$(basename "$f")"
    done

    cat > "$PORTAL_DIR/scoreviewer.portal" <<EOF
[portal]
DBusName=${BUS_NAME}
Interfaces=org.freedesktop.impl.portal.FileChooser;
UseIn=gnome;ubuntu;
EOF

    cat > "$DBUS_SERVICE_FILE" <<EOF
[D-BUS Service]
Name=${BUS_NAME}
Exec=${RUNNER}
SystemdService=score-viewer-portal.service
EOF

    cat > "$SYSTEMD_SERVICE_FILE" <<EOF
[Unit]
Description=Score Viewer XDG Desktop Portal (FileChooser)
PartOf=graphical-session.target

[Service]
Type=dbus
BusName=${BUS_NAME}
ExecStart=${RUNNER}
Restart=on-failure
RestartSec=2

[Install]
WantedBy=graphical-session.target
EOF

    cat > "$XDG_DROPIN_FILE" <<EOF
[Service]
Environment=XDG_DESKTOP_PORTAL_DIR=%h/.local/share/score-viewer/portals
EOF

    if [ -f "$PORTALS_CONF_FILE" ] && ! grep -q "scoreviewer" "$PORTALS_CONF_FILE" 2>/dev/null; then
        cp "$PORTALS_CONF_FILE" "$PORTALS_CONF_BACKUP"
    fi

    cat > "$PORTALS_CONF_FILE" <<EOF
[preferred]
default=gnome;gtk;
org.freedesktop.impl.portal.FileChooser=scoreviewer;gnome;gtk;
org.freedesktop.impl.portal.Secret=gnome-keyring;
EOF

    systemctl --user daemon-reload
    systemctl --user stop score-viewer-portal.service 2>/dev/null || true
    systemctl --user restart xdg-desktop-portal.service

    echo "Score Viewer file-chooser portal installed and activated."
    echo "To revert at any time, run: $0 --uninstall"
}

uninstall_portal() {
    systemctl --user stop score-viewer-portal.service 2>/dev/null || true

    rm -f "$DBUS_SERVICE_FILE" "$SYSTEMD_SERVICE_FILE" "$XDG_DROPIN_FILE"
    rm -rf "$PORTAL_DIR"

    if [ -f "$PORTALS_CONF_BACKUP" ]; then
        mv "$PORTALS_CONF_BACKUP" "$PORTALS_CONF_FILE"
    elif [ -f "$PORTALS_CONF_FILE" ] && grep -q "scoreviewer" "$PORTALS_CONF_FILE" 2>/dev/null; then
        rm -f "$PORTALS_CONF_FILE"
    fi

    rmdir "$XDG_DROPIN_DIR" 2>/dev/null || true
    rmdir "$HOME/.local/share/score-viewer" 2>/dev/null || true

    systemctl --user daemon-reload
    systemctl --user restart xdg-desktop-portal.service

    echo "Score Viewer file-chooser portal uninstalled. Restored standard Ubuntu file picker."
}

status_portal() {
    echo "=== Configuration ==="
    [ -f "$PORTALS_CONF_FILE" ] && echo "portals.conf: present" || echo "portals.conf: absent"
    [ -f "$XDG_DROPIN_FILE" ] && echo "systemd drop-in: present" || echo "systemd drop-in: absent"
    [ -f "$PORTAL_DIR/scoreviewer.portal" ] && echo "scoreviewer.portal: present" || echo "scoreviewer.portal: absent"
    echo ""
    echo "=== Services ==="
    systemctl --user is-active xdg-desktop-portal.service score-viewer-portal.service 2>&1 || true
}

case "${1:---install}" in
    --install|install)
        install_portal
        ;;
    --uninstall|uninstall)
        uninstall_portal
        ;;
    --status|status)
        status_portal
        ;;
    *)
        echo "Usage: $0 [--install | --uninstall | --status]"
        exit 1
        ;;
esac
