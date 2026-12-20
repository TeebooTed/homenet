#!/bin/sh
# Install Homenet (home network check-up, a project of nDessk) as a 'homenet' command, for the current user only (no admin rights).
#
#   sh install.sh               install (or update)
#   sh install.sh --uninstall   remove the program (your household reports are kept)
#   sh install.sh --yes         don't ask before adding the command to your shell's PATH
#
# Works on macOS and Linux. Needs Python 3.8 or newer, which is all the tool itself needs.
set -eu

APP=homenet
OLD_APP=homenet-checkup   # name used before the Homenet rename
SRC_DIR=$(cd "$(dirname "$0")" && pwd)
DATA_HOME=${XDG_DATA_HOME:-$HOME/.local/share}
LIB_DIR="$DATA_HOME/$APP"
BIN_DIR="$HOME/.local/bin"
YES=0
ACTION=install
for arg in "$@"; do
    case "$arg" in
        --uninstall) ACTION=uninstall ;;
        --yes|-y) YES=1 ;;
        -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
        *) echo "Unknown option: $arg" >&2; exit 2 ;;
    esac
done

say() { printf '%s\n' "$*"; }

if [ "$ACTION" = uninstall ]; then
    rm -f "$BIN_DIR/$APP" "$BIN_DIR/$APP-gui" "$BIN_DIR/$OLD_APP"
    rm -rf "${LIB_DIR:?}" "${DATA_HOME:?}/$OLD_APP"
    say "Removed $APP. Household reports in ~/homenet-checkups were kept; delete that folder yourself if you want them gone."
    exit 0
fi

# ---- find a Python 3.8+
OS=$(uname -s)
PY=""
for cand in python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3; do
    if command -v "$cand" >/dev/null 2>&1 && "$cand" -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1; then
        PY=$(command -v "$cand")
        break
    fi
done
if [ -z "$PY" ]; then
    if [ "$OS" = Darwin ]; then
        say "This Mac needs Python 3, which comes with Apple's free command line tools."
        say "A window should open asking to install them: click Install, wait for it to finish, then run this installer again."
        xcode-select --install >/dev/null 2>&1 || true
    else
        say "Python 3.8 or newer is needed. Install it with your package manager, e.g.:"
        say "  Debian/Ubuntu: sudo apt install python3      Fedora: sudo dnf install python3      Arch: sudo pacman -S python"
    fi
    exit 1
fi

# ---- the program: homenet.py (+ homenet_gui.py for the browser window), or the bundled .pyz, plus launchers
if [ -f "$SRC_DIR/homenet.py" ]; then
    TOOL="$SRC_DIR/homenet.py"
elif [ -f "$SRC_DIR/homenet.pyz" ]; then
    TOOL="$SRC_DIR/homenet.pyz"
else
    say "Can't find homenet.py or homenet.pyz next to this installer." >&2
    exit 1
fi
mkdir -p "$LIB_DIR" "$BIN_DIR"
rm -f "$LIB_DIR/homenet.py" "$LIB_DIR/homenet.pyz" "$LIB_DIR/homenet_audit.py" "$LIB_DIR/homenet_gui.py" "$LIB_DIR/homenet-checkup.pyz"
cp "$TOOL" "$LIB_DIR/"
if [ "$TOOL" = "$SRC_DIR/homenet.py" ]; then
    if [ -f "$SRC_DIR/homenet_gui.py" ]; then
        cp "$SRC_DIR/homenet_gui.py" "$LIB_DIR/"
    else
        say "Note: homenet_gui.py isn't here, so only the terminal version is installed (no browser window)."
    fi
fi
TARGET="$LIB_DIR/$(basename "$TOOL")"
cat > "$BIN_DIR/$APP" <<LAUNCHER
#!/bin/sh
# Launcher installed by $APP's install.sh
exec "$PY" "$TARGET" "\$@"
LAUNCHER
chmod 755 "$BIN_DIR/$APP"
# homenet-gui: opens the point-and-click window in the browser (same as 'homenet --gui')
cat > "$BIN_DIR/$APP-gui" <<LAUNCHER
#!/bin/sh
# Launcher installed by $APP's install.sh
exec "$PY" "$TARGET" --gui "\$@"
LAUNCHER
chmod 755 "$BIN_DIR/$APP-gui"
# tidy an install made under the old name
if [ -e "$BIN_DIR/$OLD_APP" ] || [ -d "$DATA_HOME/$OLD_APP" ]; then
    rm -f "$BIN_DIR/$OLD_APP"; rm -rf "${DATA_HOME:?}/$OLD_APP"
    say "Replaced the older '$OLD_APP' install."
fi
VERSION=$("$BIN_DIR/$APP" --version 2>/dev/null || echo "$APP")
say "Installed $VERSION"
say "  program:  $TARGET"
say "  command:  $BIN_DIR/$APP   (uses $PY)"
say "  window:   $BIN_DIR/$APP-gui   (point-and-click window in your web browser; 'homenet' with no options opens it too)"

# ---- make sure the command can be found
case ":$PATH:" in
    *":$BIN_DIR:"*) ON_PATH=1 ;;
    *) ON_PATH=0 ;;
esac
if [ "$ON_PATH" = 0 ]; then
    case "${SHELL:-}" in
        */zsh) RC="$HOME/.zprofile" ;;
        */bash) if [ "$OS" = Darwin ]; then RC="$HOME/.bash_profile"; else RC="$HOME/.bashrc"; fi ;;
        */fish) RC="" ;;
        *) RC="$HOME/.profile" ;;
    esac
    # shellcheck disable=SC2016  # written literally into the profile, expanded at login
    LINE='export PATH="$HOME/.local/bin:$PATH"'
    if [ -z "$RC" ]; then
        say ""
        say "Add the command to your PATH (fish shell):  fish_add_path ~/.local/bin"
    elif [ -f "$RC" ] && grep -qs '.local/bin' "$RC"; then
        say ""
        say "Open a new terminal window to use '$APP' ($RC already adds ~/.local/bin)."
    else
        ANSWER=y
        if [ "$YES" = 0 ] && [ -t 0 ]; then
            printf "Add ~/.local/bin to your PATH in %s so '%s' works in new terminals? [Y/n] " "$RC" "$APP"
            read -r ANSWER || ANSWER=n
        fi
        case "$ANSWER" in
            n|N|no|No) say "Skipped. Run it as $BIN_DIR/$APP, or add this line to $RC:  $LINE" ;;
            *) printf '\n# Added by %s installer\n%s\n' "$APP" "$LINE" >> "$RC"
               say "Added ~/.local/bin to your PATH in $RC. Open a new terminal window, then run: $APP" ;;
        esac
    fi
fi

# ---- optional system tools: the check-up runs without them, but sees more with them
MISSING=""
if [ "$OS" = Linux ]; then
    for t in ip ping nmcli iw; do
        PATH="$PATH:/usr/sbin:/sbin" command -v "$t" >/dev/null 2>&1 || MISSING="$MISSING $t"
    done
    if [ -n "$MISSING" ]; then
        say ""
        say "Optional tools not found:$MISSING"
        say "  ip / ping: finding devices   nmcli: Wi-Fi details and nearby networks   iw: signal strength and WPS"
        say "  Debian/Ubuntu: sudo apt install iproute2 iputils-ping network-manager iw"
        say "  Fedora: sudo dnf install iproute iputils NetworkManager iw"
    fi
else
    say ""
    say "On macOS, the first scan may ask to let Terminal find devices on your local network: click Allow."
fi
say ""
say "Run '$APP' with no options (or '$APP-gui') for the point-and-click window, '$APP --text' for the terminal questions, or '$APP --help' for everything else."
