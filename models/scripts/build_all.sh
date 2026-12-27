#!/usr/bin/env bash
# Rebuilds every model in ../ from the Blender Python scripts (.blend, .glb, .gltf).
#   pip install bpy pillow scipy     (built here with bpy 5.0.1 on Python 3.11)
#   ./build_all.sh                   fast game-LOD web build
#   FULL=1 ./build_all.sh            full 2048 px studio bakes + Cycles previews
set -euo pipefail
cd "$(dirname "$0")"
if [ "${FULL:-0}" = "1" ]; then
  python3 build_huerfano45.py
  python3 build_s12_stoper.py
  python3 build_powerline880.py
  python3 build_arsenal_weapons.py
  python3 build_townie.py
  python3 build_fp_hands.py
else
  EOW_QUICK=1 EOW_NORENDER=1 EOW_TEX=512  python3 build_huerfano45.py
  S12_QUICK=1 S12_NORENDER=1 EOW_TEX=1024 python3 build_s12_stoper.py
  EOW_QUICK=1 EOW_NORENDER=1              python3 build_powerline880.py
  EOW_QUICK=1 EOW_NORENDER=1              python3 build_arsenal_weapons.py
  EOW_QUICK=1 EOW_NORENDER=1 EOW_GAME_LOD=1 python3 build_townie.py
  EOW_QUICK=1 EOW_NORENDER=1              python3 build_fp_hands.py
fi
ls -lh ../*.blend ../*.glb ../*.gltf
