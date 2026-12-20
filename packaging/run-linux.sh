#!/bin/sh
# Run the Homenet home network check-up (needs python3, which almost every Linux desktop has).
cd "$(dirname "$0")" || exit 1
TOOL="homenet.pyz"; [ -f "$TOOL" ] || TOOL="homenet.py"
exec python3 "$TOOL" "$@"
