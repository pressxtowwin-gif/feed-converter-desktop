#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

if [[ "$(uname -s)" != "Darwin" ]]; then
    echo "This build must run on macOS." >&2
    exit 1
fi

cd "${PROJECT_ROOT}"

python3 -m pip install -r requirements-macos-build.txt
python3 -m PyInstaller --noconfirm --clean "Feed Converter Desktop.spec"

# The portable workspace deliberately lives beside, rather than inside, the
# replaceable application bundle.
mkdir -p \
    dist/data/projects \
    dist/data/logs \
    dist/data/cache \
    dist/data/settings \
    dist/data/templates

echo
echo "Built: ${PROJECT_ROOT}/dist/Feed Converter Desktop.app"
echo "Keep the ${PROJECT_ROOT}/dist/data directory beside the application."
