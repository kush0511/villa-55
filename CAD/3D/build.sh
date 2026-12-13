#!/bin/sh
# Villa 55 - rebuild the 3D model and renders (macOS / Linux; build.bat does the same on Windows).
#   ./build.sh                 rebuild architecture.blend + furnishing (fast, ~5 s)
#   ./build.sh exterior        + exterior stills       (draft quality)
#   ./build.sh interiors       + interior stills
#   ./build.sh tour            + 360 panoramas and the walkthrough page
#   ./build.sh all final       everything at final quality (slow: leave it running)
set -e
cd "$(dirname "$0")"
BLENDER=${BLENDER:-$(command -v blender || echo /Applications/Blender.app/Contents/MacOS/Blender)}
PY=$(ls -d "$(dirname "$(dirname "$BLENDER")")"/Resources/*/python/bin/python3* 2>/dev/null | head -1)
[ -n "$PY" ] || PY=$(ls -d /Applications/Blender.app/Contents/Resources/*/python/bin/python3* | head -1)
WHAT=$1
QUALITY=${2:-draft}
PYLIB=tools/blender/_pylib_$("$PY" -c 'import sys; print(sys.platform)')

if [ ! -d "$PYLIB/shapely" ]; then
  echo "== Installing shapely for Blender's Python into $PYLIB (once)"
  "$PY" -m pip install --quiet --target "$PYLIB" shapely==2.2.0
  rm -rf "$PYLIB"/numpy* "$PYLIB"/bin   # Blender ships its own numpy
fi
if [ ! -d assets/models ]; then
  echo "== Downloading the Poly Haven furniture and plants (CC0, ~1.3 GB, once)"
  "$PY" tools/fetch_assets.py models
fi

echo "== Rebuilding architecture.blend from source/house.json + source/design.json"
"$BLENDER" -b -P tools/blender/build_architecture.py
if [ ! -f interior.blend ]; then
  echo "== Creating interior.blend"
  "$BLENDER" -b -P tools/blender/setup_interior.py
fi
echo "== Furnishing interior.blend from source/furniture.json"
"$BLENDER" -b interior.blend -P tools/blender/furnish.py
[ -z "$WHAT" ] && { echo "== Done."; exit 0; }
echo "== Rendering $WHAT ($QUALITY)"
"$BLENDER" -b interior.blend -P tools/blender/render.py -- "$WHAT" "$QUALITY"
case "$WHAT" in tour|all) "$PY" tools/make_tour.py ;; esac
echo "== Done."
