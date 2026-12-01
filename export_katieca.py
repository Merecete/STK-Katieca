"""Exportiert katieca.blend als SuperTuxKart-Kart.

Aufruf: blender --background stk_katieca/katieca.blend --python stk_katieca/export_katieca.py -- <zielordner>
"""
import os
import shutil
import sys

import addon_utils
import bpy

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
HIER = os.path.dirname(os.path.abspath(__file__))
ziel = os.path.abspath(args[0] if args else os.path.join(HIER, "export", "katieca"))
os.makedirs(ziel, exist_ok=True)

for mod in ("bl_ext.user_default.io_scene_spm", "bl_ext.user_default.io_antarctica_scene"):
    addon_utils.enable(mod, default_set=True)

bpy.context.scene.frame_set(11)
res = bpy.ops.screen.stk_kart_export(filepath=os.path.join(ziel, "katieca"))
for f in ("katieca_icon.png", "katieca_map_icon.png", "katieca_shadow.png"):
    shutil.copy(os.path.join(HIER, "textures", f), ziel)
shutil.copy(os.path.join(HIER, "licenses.txt"), ziel)
print("Export:", res, "->", ziel)
