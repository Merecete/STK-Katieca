"""Rendert Vorschaubilder aus katieca.blend.

Aufruf: blender --background stk_katieca/katieca.blend --python stk_katieca/render_preview.py -- [frame]
"""
import math
import os
import sys

import bpy
from mathutils import Vector

HIER = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HIER, "previews")
os.makedirs(OUT, exist_ok=True)

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
frame = int(args[0]) if args else 11

sc = bpy.context.scene
sc.frame_set(frame)
try:
    sc.render.engine = "BLENDER_EEVEE"
except TypeError:
    sc.render.engine = "BLENDER_EEVEE_NEXT"
sc.render.film_transparent = True
sc.view_settings.view_transform = "Standard"

world = bpy.data.worlds.new("w")
world.use_nodes = True
nt = world.node_tree
bg = nt.nodes.get("Background") or nt.nodes.new("ShaderNodeBackground")
wout = nt.nodes.get("World Output") or nt.nodes.new("ShaderNodeOutputWorld")
nt.links.new(bg.outputs[0], wout.inputs[0])
bg.inputs[0].default_value = (0.55, 0.52, 0.62, 1)
bg.inputs[1].default_value = 0.9
sc.world = world

for nm, energy, rot in (("key", 3.5, (-50, 0, -30)), ("fill", 1.5, (55, 0, 150))):
    sun = bpy.data.objects.new(nm, bpy.data.lights.new(nm, "SUN"))
    sun.data.energy = energy
    sun.rotation_euler = tuple(math.radians(a) for a in rot)
    sc.collection.objects.link(sun)

cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
sc.collection.objects.link(cam)
sc.camera = cam


def look(loc, target, lens=50):
    cam.location = Vector(loc)
    d = Vector(target) - cam.location
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    cam.data.lens = lens


sc.render.resolution_x, sc.render.resolution_y = 900, 700
views = {
    "vorne_schraeg": ((-1.9, 2.4, 1.2), (0, -0.05, 0.4), 50),
    "hinten_schraeg": ((1.9, -2.6, 1.3), (0, -0.1, 0.4), 50),
    "seite": ((3.0, 0.0, 0.6), (0, -0.05, 0.4), 50),
    "gesicht": ((-0.25, 0.95, 0.85), (0, -0.16, 0.72), 70),
    "gesicht_frontal": ((0.0, 1.1, 0.80), (0, -0.16, 0.76), 55),
    "pfoten": ((-0.35, 0.60, 0.62), (0, 0.10, 0.44), 55),
    "pfote_nah": ((0.30, 0.42, 0.62), (0.085, 0.10, 0.44), 80),
    "front_achse": ((0.35, 2.0, 0.42), (0.25, 0.55, 0.2), 45),
    "rad": ((1.3, 0.75, 0.25), (0.47, 0.55, 0.15), 60),
    "plan": ((-0.35, 0.85, 1.05), (-0.02, 0.05, 0.56), 50),
    "zeichnen": ((0.42, -0.30, 1.05), (-0.01, 0.10, 0.54), 45),
    "grill": ((0.3, 1.65, 0.38), (0, 1.0, 0.2), 70),
    "kiste": ((0.75, -1.15, 1.05), (0, -0.6, 0.42), 55),
    "schuhe":((0.75, 0.85, 0.85), (0.05, 0.33, 0.18), 50),
    "schuhe_seite": ((0.9, 0.55, 0.62), (0.09, 0.32, 0.28), 60),
    "lehne": ((1.6, -1.6, 0.9), (0, -0.55, 0.5), 50),
    "heck": ((0.6, -2.0, 0.7), (0, -0.82, 0.37), 60),
    "oben_hinten": ((0.15, -1.0, 1.45), (0, -0.2, 0.8), 50),
}
for name, (loc, tgt, lens) in views.items():
    look(loc, tgt, lens)
    sc.render.filepath = os.path.join(OUT, f"{name}_f{frame}.png")
    bpy.ops.render.render(write_still=True)
print("Vorschau fertig")
