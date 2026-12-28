#!/usr/bin/env sh
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
ROOT="$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT"

NO_PAUSE=0
for arg in "$@"; do
    case "$arg" in
        --nopause) NO_PAUSE=1 ;;
    esac
done

. "$SCRIPT_DIR/resolve_python.sh"

REBUILD_EXIT_CODE=0
"$PYTHON_CMD" -u "$ROOT/log2topic.py" rebuild "$@" || REBUILD_EXIT_CODE=$?
if [ "$REBUILD_EXIT_CODE" -ne 0 ]; then
    echo "[ERROR] Source ID rebuild failed." >&2
    if [ "$NO_PAUSE" -eq 0 ] && [ -t 0 ]; then
        printf "Press Enter to continue..."
        read -r _
    fi
    exit "$REBUILD_EXIT_CODE"
fi

exit 0
