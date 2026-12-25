#!/usr/bin/env bash
# Linux installer. Run from the cloned repo. Pass --uninstall to remove.
set -euo pipefail
umask 022

NAME="big-picture-controller"
APP_DIR="/opt/$NAME"
MENU_ENTRY="/usr/local/share/applications/$NAME.desktop"
AUTOSTART="/etc/xdg/autostart/$NAME.desktop"
LOG="${XDG_STATE_HOME:-$HOME/.local/state}/$NAME.log"

die() { echo "Error: $*" >&2; exit 1; }

stop_running() {
    pkill -u "$(id -u)" -f "$APP_DIR/app.py" 2>/dev/null || return 0
    sleep 1
}

have_tray() {
    "$1" - 2>/dev/null <<'PY'
import gi
for name in ("AyatanaAppIndicator3", "AppIndicator3"):
    try:
        gi.require_version(name, "0.1")
        break
    except ValueError:
        pass
else:
    raise SystemExit(1)
PY
}

install_system_packages() {
    if have_tray "$1" && command -v wmctrl >/dev/null && "$1" -c "import ensurepip" 2>/dev/null; then
        return
    fi
    echo "Installing system packages for the tray icon and window control (may ask for your password)..."
    if command -v apt-get >/dev/null; then
        sudo apt-get install -y python3-venv python3-gi gir1.2-ayatanaappindicator3-0.1 wmctrl </dev/null
    elif command -v dnf >/dev/null; then
        sudo dnf install -y python3-gobject libayatana-appindicator-gtk3 wmctrl </dev/null
    elif command -v pacman >/dev/null; then
        sudo pacman -S --needed --noconfirm python-gobject libayatana-appindicator wmctrl </dev/null
    elif command -v zypper >/dev/null; then
        sudo zypper --non-interactive install python3-gobject typelib-1_0-AyatanaAppIndicator3-0_1 wmctrl </dev/null
    else
        false
    fi || echo "Warning: could not install them. The tray icon or Steam window closing may not work."
}

# Remove the per-user copy made by earlier installers; it would override this one.
remove_user_install() {
    local data="${XDG_DATA_HOME:-$HOME/.local/share}/$NAME"
    pkill -u "$(id -u)" -f "$data/app.py" 2>/dev/null || true
    rm -rf "$data"
    rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/$NAME.desktop"
}

main() {
    [ "$(uname -s)" = "Linux" ] || die "this installer is for Linux. On Windows use install.ps1."
    [ "$(id -u)" -ne 0 ] || die "run this as your normal user; it asks for sudo when needed."
    command -v sudo >/dev/null || die "sudo is required."

    if [ "${1:-}" = "--uninstall" ]; then
        stop_running
        sudo rm -rf "$APP_DIR"
        sudo rm -f "$MENU_ENTRY" "$AUTOSTART"
        rm -f "$LOG"
        remove_user_install
        echo "Uninstalled."
        return
    fi

    # The distro's Python is the one that can see the tray libraries.
    local python=/usr/bin/python3 here entry
    [ -x "$python" ] || python="$(command -v python3)" || die "python3 is required."
    here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
    [ -f "$here/app.py" ] || die "app.py not found. Clone the repo and run this from inside it."

    echo "Installing to $APP_DIR (may ask for your password)..."
    sudo -v || die "administrator access is required."
    install_system_packages "$python"
    stop_running
    remove_user_install

    sudo mkdir -p "$APP_DIR/icon" "$(dirname "$MENU_ENTRY")" "$(dirname "$AUTOSTART")"
    sudo install -m 644 "$here/app.py" "$here/backend_linux.py" "$APP_DIR/"
    sudo install -m 644 "$here/icon/icon.ico" "$APP_DIR/icon/"

    echo "Setting up Python environment..."
    local py="$APP_DIR/venv/bin/python"
    sudo "$python" -m venv --clear --system-site-packages "$APP_DIR/venv" || die "could not create a virtualenv."
    sudo "$py" -m pip install --quiet pystray pillow || die "could not install Python packages."
    "$py" -c "import evdev" 2>/dev/null \
        || sudo "$py" -m pip install --quiet evdev-binary \
        || die "could not install the evdev module."
    sudo "$py" -c "from PIL import Image; Image.open('$APP_DIR/icon/icon.ico').save('$APP_DIR/icon/icon.png')"
    sudo chmod -R a+rX "$APP_DIR"

    entry="[Desktop Entry]
Type=Application
Name=Big Picture Controller
Comment=Open and close Steam Big Picture with the Guide button
Exec=$py $APP_DIR/app.py
Icon=$APP_DIR/icon/icon.png
Categories=Game;
Terminal=false"
    echo "$entry" | sudo tee "$MENU_ENTRY" "$AUTOSTART" >/dev/null
    sudo chmod 644 "$MENU_ENTRY" "$AUTOSTART"

    nohup "$py" "$APP_DIR/app.py" >/dev/null 2>&1 </dev/null &
    sleep 2
    kill -0 $! 2>/dev/null || die "the program did not start. See $LOG"
    echo "Installed and running. It starts automatically when you log in."
}

main "$@"
