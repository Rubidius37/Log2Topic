#!/usr/bin/env sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
. "$ROOT/scripts/resolve_python.sh"
exec "$PYTHON_CMD" -B -u "$ROOT/log2topic.py" "$@"
