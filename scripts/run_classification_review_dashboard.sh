#!/usr/bin/env sh
set -eu

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
ROOT="$(CDPATH= cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT"

NO_PAUSE=0
for arg in "$@"; do
    if [ "$arg" = "--nopause" ]; then
        NO_PAUSE=1
    fi
done

if [ -f "$ROOT/setup_workspace.sh" ]; then
    sh "$ROOT/setup_workspace.sh"
fi

echo "======================================================================"
echo " [Log2Topic] Open Hierarchical Classification Review Dashboard"
echo "======================================================================"

. "$SCRIPT_DIR/resolve_python.sh"

if [ "$NO_PAUSE" -eq 1 ]; then
    if ! STATE_DIR="$("$PYTHON_CMD" -c 'import sys; sys.path.insert(0, sys.argv[1]); from workspace_paths import resolve_workspace_dir, resolve_workspace_state_dir; print(resolve_workspace_state_dir(sys.argv[1], resolve_workspace_dir(sys.argv[1])))' "$SCRIPT_DIR")"; then
        echo "[ERROR] Could not resolve the workspace log directory." >&2
        exit 1
    fi
    if [ -z "$STATE_DIR" ]; then
        echo "[ERROR] The workspace log directory is empty." >&2
        exit 1
    fi
    REPORT_DIR="$STATE_DIR/reports"
    mkdir -p "$REPORT_DIR"
    {
        echo ""
        echo "======================================================================"
        echo "[$(date '+%Y-%m-%d %H:%M:%S')] Starting classification review dashboard"
    } >> "$REPORT_DIR/classification_review_dashboard.log"
    exec "$PYTHON_CMD" -u "$SCRIPT_DIR/classification_review_dashboard.py" "$@" >> "$REPORT_DIR/classification_review_dashboard.log" 2>&1
fi

if ! "$PYTHON_CMD" -u "$SCRIPT_DIR/classification_review_dashboard.py" "$@"; then
    echo ""
    echo "[ERROR] Failed to start the classification review dashboard." >&2
    echo "Check Classification_Rules.md and the console output above." >&2
    if [ -t 0 ]; then
        printf "Press Enter to continue..."
        read -r _
    fi
    exit 1
fi
exit 0
