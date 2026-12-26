#!/usr/bin/env bash
set -euo pipefail

# Run from the repository root, regardless of the caller's directory.
cd "$(dirname "${BASH_SOURCE[0]}")/.."
echo "in $(pwd)"

# Point to an extracted ExifTool distribution containing exiftool and lib/.
EXIFTOOL_DIR="$(realpath "${EXIFTOOL_DIR:?Set EXIFTOOL_DIR to the extracted ExifTool directory}")"
test -x "$EXIFTOOL_DIR/exiftool"
test -d "$EXIFTOOL_DIR/lib"

uv venv --python 3.14 .venv-py314

PYTHON="$PWD/.venv-py314/bin/python"
uv pip install --python "$PYTHON" -e .
uv pip install --python "$PYTHON" git+https://github.com/yellowdolphin/autolevels.git@debug-core22
uv pip check --python "$PYTHON"

"$PYTHON" -m PyInstaller \
  src/retroshine/main.py \
  --name RetroShine \
  --onedir \
  --clean \
  --noconfirm \
  --paths src \
  --add-data "models:models" \
  --add-data "icons:icons" \
  --add-data "LICENSE:." \
  --add-data "NOTICE.txt:." \
  --add-data "translations/mo:locale" \
  --add-data "$EXIFTOOL_DIR:exiftool" \
  --collect-data autolevels \
  --hidden-import autolevels.data \
  --collect-submodules autolevels.export \
  --copy-metadata imageio \
  --collect-data lcms2 \
  --collect-all imagecodecs \
  --exclude-module tkinter \
  --runtime-hook scripts/rthook_ldlibpath.py
