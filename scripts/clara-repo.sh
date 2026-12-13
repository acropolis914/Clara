#!/usr/bin/env bash
# Launch the in-repo Clara build (used by the desktop entry until the system
# install is replaced). Keeps the working directory where the frontend expects it.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT/source/frontend"
exec python3 ./carla "$@"
