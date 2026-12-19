#!/bin/bash
# Double-click this file in Finder to run the Homenet home network check-up.
# (First time: right-click it → Open → Open, because it didn't come from the App Store.)
cd "$(dirname "$0")"
TOOL="homenet.pyz"; [ -f "$TOOL" ] || TOOL="homenet.py"
if ! /usr/bin/xcode-select -p >/dev/null 2>&1 && [ ! -x /usr/local/bin/python3 ] && [ ! -x /opt/homebrew/bin/python3 ]; then
  echo "This Mac needs Apple's free command line tools (they include Python)."
  echo "A window will ask to install them: click Install, wait for it to finish, then double-click this file again."
  /usr/bin/xcode-select --install 2>/dev/null
  read -r -p "Press Enter to close ... " _
  exit 0
fi
python3 "$TOOL"
