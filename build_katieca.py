"""Baut das SuperTuxKart-Kart „Katieca“ (Fahrerin + Go-Kart) in Blender.

Aufruf:
  blender --background --python stk_katieca/build_katieca.py

Ergebnis: stk_katieca/katieca.blend
Koordinaten: Blender-Meter, vorne = +Y, oben = +Z, Boden bei Z = 0.
"""
import math
import os
import random

import bmesh
import bpy
from mathutils import Matrix, Quaternion, Vector

HIER = os.path.dirname(os.path.abspath(__file__))
TEX = os.path.join(HIER, "textures")
BLEND = os.path.join(HIER, "katieca.blend")

BONES = ["ROOT", "BODY", "HEAD", "STEER", "TAIL", "ARM_L", "ARM_R", "FORE_R", "PLAN", "PEN"]

# Palettenindizes (siehe make_textures.py)
C = {name: i for i, name in enumerate([
    "schwarz", "dunkelviolett", "violett", "lavendel", "hell_lavendel", "weiss",
    "haut", "haut_schatten", "reifen", "metall", "papier", "blaupause", "haar",
    "haar_spitze", "hoodie", "sitz", "chrom", "rueckleuchte", "nase",
    "haar_mitte", "hoodie_dunkel", "holz", "mine", "radierer", "stift", "pfote_ballen",
    "lampenglas", "lampenglas_hell", "reifen_flanke", "holz_dunkel"])}
GRID = 8

# Materialreihenfolge, in jedem Teilobjekt gleich
M_PAL, M_FACE, M_BANNER, M_PRINT, M_WOOD, M_LAMP, M_PLAN = 0, 1, 2, 3, 4, 5, 6


# ---------------------------------------------------------------------------
def reset_scene():
    bpy.ops.wm.read_homefile(use_empty=True)
    for coll in (bpy.data.meshes, bpy.data.materials, bpy.data.images,
                 bpy.data.armatures, bpy.data.actions):
        for item in list(coll):
            coll.remove(item)


def make_material(name, image_file, closest=False, alpha=False, stk_shader=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf is None:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        bsdf.name = "Principled BSDF"
        out = nt.nodes.get("Material Output") or nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(bsdf.outputs[0], out.inputs[0])
    bsdf.inputs["Roughness"].default_value = 0.6
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(os.path.join(TEX, image_file), check_existing=True)
    if closest:
        tex.interpolation = "Closest"
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    if alpha:
        nt.links.new(tex.outputs["Alpha"], bsdf.inputs["Alpha"])
    if stk_shader:
        mat["shader"] = stk_shader          # wird vom STK-Exporter in materials.xml geschrieben
    return mat


MATS = []


def palette_uv(idx):
    cx, cy = idx % GRID, idx // GRID
    return ((cx + 0.5) / GRID, 1.0 - (cy + 0.5) / GRID)


# ---------------------------------------------------------------------------
# Geometrie-Helfer (arbeiten in einem bmesh)
def align_z(direction):
    return direction.to_track_quat("Z", "Y").to_matrix().to_4x4()


def scale_m(sx, sy, sz):
    return Matrix.Diagonal((sx, sy, sz, 1.0))


def g_ellipsoid(bm, center, radii, segs=24, rings=14, rot=None):
    m = Matrix.Translation(center) @ (rot or Matrix()) @ scale_m(*radii)
    return bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0, matrix=m)["verts"]


def g_box(bm, center, size, rot=None, bevel=0.0, segs=2):
    m = Matrix.Translation(center) @ (rot or Matrix()) @ scale_m(*size)
    verts = bmesh.ops.create_cube(bm, size=1.0, matrix=m)["verts"]
    if bevel > 0:
        edges = list({e for v in verts for e in v.link_edges})
        bmesh.ops.bevel(bm, geom=edges + verts, offset=bevel, segments=segs,
                        affect="EDGES", profile=0.5)
    return verts


def g_cone(bm, p0, p1, r0, r1, segs=12, squash=None):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    m = Matrix.Translation((p0 + p1) / 2) @ align_z(d)
    if squash:
        m = m @ scale_m(squash[0], squash[1], 1.0)
    return bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r0,
                                 radius2=max(r1, 0.0), depth=d.length, matrix=m)["verts"]


def g_torus(bm, center, major, minor, normal, segs=24, ring=8):
    m = Matrix.Translation(center) @ align_z(Vector(normal))
    grid = []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        row = []
        for j in range(ring):
            b = 2 * math.pi * j / ring
            r = major + minor * math.cos(b)
            p = Vector((r * math.cos(a), r * math.sin(a), minor * math.sin(b)))
            row.append(bm.verts.new(m @ p))
        grid.append(row)
    for i in range(segs):
        for j in range(ring):
            bm.faces.new((grid[i][j], grid[(i + 1) % segs][j],
                          grid[(i + 1) % segs][(j + 1) % ring], grid[i][(j + 1) % ring]))
    return [v for row in grid for v in row]


def catmull(points, t):
    n = len(points) - 1
    f = min(t * n, n - 1e-6)
    i = int(f)
    u = f - i
    p0 = points[max(i - 1, 0)]
    p1 = points[i]
    p2 = points[i + 1]
    p3 = points[min(i + 2, n)]
    return 0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u
                  + (-p0 + 3 * p1 - 3 * p2 + p3) * u * u * u)


def g_tube(bm, points, radius_fn, rings=28, segs=14, jag=0.0):
    """Röhre entlang eines Catmull-Rom-Pfads; radius_fn(t). jag = Fell-Zacken."""
    pts = [Vector(p) for p in points]
    loops = []
    prev_side = None
    for k in range(rings + 1):
        t = k / rings
        c = catmull(pts, t)
        tan = (catmull(pts, min(t + 0.01, 1.0)) - catmull(pts, max(t - 0.01, 0.0))).normalized()
        side = prev_side or tan.orthogonal().normalized()
        side = (side - tan * side.dot(tan)).normalized()
        prev_side = side
        up = tan.cross(side).normalized()
        r = radius_fn(t)
        ring = []
        for j in range(segs):
            a = 2 * math.pi * j / segs
            rr = r * (1.0 + (jag if (j + k) % 2 == 0 else -jag * 0.3)) if r > 1e-4 else 0.0
            ring.append(bm.verts.new(c + (side * math.cos(a) + up * math.sin(a)) * rr))
        loops.append(ring)
    for k in range(rings):
        for j in range(segs):
            bm.faces.new((loops[k][j], loops[k][(j + 1) % segs],
                          loops[k + 1][(j + 1) % segs], loops[k + 1][j]))
    start = bm.verts.new(catmull(pts, 0.0))
    end = bm.verts.new(catmull(pts, 1.0))
    for j in range(segs):
        bm.faces.new((loops[0][(j + 1) % segs], loops[0][j], start))
        bm.faces.new((loops[-1][j], loops[-1][(j + 1) % segs], end))
    return [v for ring in loops for v in ring] + [start, end]


def g_quad(bm, corners):
    vs = [bm.verts.new(Vector(c)) for c in corners]
    bm.faces.new(vs)
    return vs


def g_loft(bm, rings, cap=True):
    """Verbindet gleich große Ringe (Listen von Punkten) zu einer Röhre."""
    vr = [[bm.verts.new(Vector(p)) for p in ring] for ring in rings]
    n = len(vr[0])
    for a, b in zip(vr, vr[1:]):
        for j in range(n):
            bm.faces.new((a[j], a[(j + 1) % n], b[(j + 1) % n], b[j]))
    if cap:
        bm.faces.new(list(reversed(vr[0])))
        bm.faces.new(vr[-1])
    return vr


def ring_xz(xc, y, zc, r, n, a0=0.0):
    return [(xc + r * math.cos(a0 + 2 * math.pi * k / n), y, zc + r * math.sin(a0 + 2 * math.pi * k / n))
            for k in range(n)]


def flat_cone(bm, a, b, r, normal, squash=0.45, segs=8):
    """Kegel von a nach b, Querschnitt entlang 'normal' gestaucht (Haarsträhne)."""
    d = (b - a).normalized()
    x = Vector(normal) - d * Vector(normal).dot(d)
    x.normalize()
    y = d.cross(x)
    rotm = Matrix((x, y, d)).transposed().to_4x4()
    m = Matrix.Translation((a + b) / 2) @ rotm @ scale_m(squash, 1.0, 1.0)
    bmesh.ops.create_cone(bm, cap_ends=True, segments=segs, radius1=r, radius2=0.0,
                          depth=(b - a).length, matrix=m)


# ---------------------------------------------------------------------------
# Teilobjekte
PARTS = []


def part(name, build, color=C["schwarz"], mat=M_PAL, weights=None, smooth=False,
         uv=None, face_color=None, face_mat=None, normal_out=None, wrap=False):
    """build(bm) erzeugt Geometrie.
    color/face_color(face)->Palettenindex, uv(loop, face)->(u,v) für Texturmaterialien,
    weights: dict oder fn(co)->dict, normal_out: Normalen in diese Richtung drehen,
    wrap: UV-Naht-Korrektur für umlaufende Texturen."""
    bm = bmesh.new()
    build(bm)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
    bm.normal_update()
    if normal_out is not None:
        for f in bm.faces:
            if f.normal.dot(Vector(normal_out)) < 0:
                f.normal_flip()
    else:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    uvl = bm.loops.layers.uv.verify()
    dl = bm.verts.layers.deform.verify()
    for f in bm.faces:
        f.smooth = smooth
        m = face_mat(f) if face_mat else mat
        f.material_index = m
        if m == M_PAL:
            idx = face_color(f) if face_color else color
            u = palette_uv(idx)
            for lp in f.loops:
                lp[uvl].uv = u
        else:
            uvs = [uv(lp, f) for lp in f.loops]
            us = [a[0] for a in uvs]
            if wrap and max(us) - min(us) > 0.5:
                uvs = [(a[0] + 1.0 if a[0] < 0.5 else a[0], a[1]) for a in uvs]
            for lp, a in zip(f.loops, uvs):
                lp[uvl].uv = a
    w_src = weights if weights is not None else {"ROOT": 1.0}
    for v in bm.verts:
        w = w_src(v.co) if callable(w_src) else w_src
        for bname, val in w.items():
            if val > 1e-4:
                v[dl][BONES.index(bname)] = val
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for mat_ in MATS:
        me.materials.append(mat_)
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    for b in BONES:
        ob.vertex_groups.new(name=b)
    PARTS.append(ob)
    return ob


def lerp_w(a, b, t):
    t = max(0.0, min(1.0, t))
    return {a: 1.0 - t, b: t}


# ---------------------------------------------------------------------------
# Maße
HEAD_C = Vector((0.0, -0.16, 0.74))
HEAD_R = 0.19
HEAD_SX = 1.06
WHEEL_C = Vector((0.0, 0.10, 0.44))            # Lenkrad-Mitte
COLUMN_BASE = Vector((0.0, 0.40, 0.25))
STEER_DIR = (COLUMN_BASE - WHEEL_C).normalized()  # zeigt vom Fahrer weg

PENCIL_X, PENCIL_Z, PENCIL_R = 0.27, 0.20, 0.095
PENCIL_BACK, PENCIL_FRONT = -0.86, 0.62
GEO = dict(W=0.84, H=0.40, Y=-1.02, Z=0.58, TILT=8.0, T=0.018)


def head_point(lon_deg, lat_deg, k=1.0):
    """Punkt auf der Kopfoberfläche; lon 0 = vorne, + = Fahrerinnen-links (-X)."""
    lon, lat = math.radians(lon_deg), math.radians(lat_deg)
    n = Vector((-math.sin(lon) * math.cos(lat), math.cos(lon) * math.cos(lat), math.sin(lat)))
    return HEAD_C + Vector((n.x * HEAD_SX, n.y, n.z)) * HEAD_R * k


def hair_profile_point(lon_deg, h, dz):
    lon = math.radians(lon_deg)
    return HEAD_C + Vector((-math.sin(lon) * h * HEAD_SX, math.cos(lon) * h - 0.06, dz)) * HEAD_R


def geo_point(u, v, top=True):
    """Punkt auf dem Geodreieck: u = 0..1 entlang der Hypotenuse (links->rechts), v = 0..1 zur Spitze."""
    W, H = GEO["W"], GEO["H"]
    p = Vector(((u - 0.5) * W, v * H, GEO["T"] / 2 if top else -GEO["T"] / 2))
    m = Matrix.Translation((0, GEO["Y"], GEO["Z"])) @ Matrix.Rotation(math.radians(GEO["TILT"]), 4, "X")
    return m @ p


def elbow_point(s):
    sh, wr, _ = arm_points(s)
    return sh.lerp(wr, 0.5) + Vector((0.05 * s, 0.0, -0.07))


def arm_points(s):
    out = Vector((s, 0, 0))
    rim = WHEEL_C + out * 0.085
    sh = Vector((0.155 * s, -0.20, 0.47))
    wr = rim + (-STEER_DIR) * 0.055 + out * 0.02
    return sh, wr, rim


# Auswahlbildschirm: Katieca hält ein Klemmbrett mit Plan und schreibt darauf
BOARD_C = Vector((-0.02, 0.10, 0.56))             # Mitte des Plans
BOARD_U = Vector((1, 0, 0))                       # nach rechts (aus ihrer Sicht)
BOARD_V = Vector((0, 0.64, 0.77)).normalized()   # schräg nach oben, hochkant gehalten
BOARD_N = BOARD_U.cross(BOARD_V).normalized()    # zeigt zu ihrem Gesicht
BOARD_W, BOARD_H = 0.31, 0.44                     # DIN-A0-Verhältnis, hochkant vor ihr
HAND_TARGET = {-1: Vector((-0.175, 0.06, 0.52)), 1: Vector((0.04, 0.047, 0.575)) + BOARD_N * 0.09}


def sheet_point(u, v, lift=0.0):
    """Punkt auf dem leicht gewellten Papier; u, v in -0.5..0.5."""
    sag = -0.012 * max(0.0, v) ** 2 * 4.0               # oberer Rand biegt sich leicht nach hinten
    curl = 0.018 * (abs(u) * 2) ** 3                     # Seitenränder wölben sich etwas hoch
    wave = 0.004 * math.sin(u * 9.0 + v * 4.0)           # Papier ist nicht ganz glatt
    return BOARD_C + BOARD_U * (u * BOARD_W) + BOARD_V * (v * BOARD_H) + BOARD_N * (sag + curl + wave + lift)



def selection_rot(s):
    """Rotation des Arms (um die Schulter) für die Auswahlpose."""
    sh, wr, _ = arm_points(s)
    return (wr - sh).rotation_difference(HAND_TARGET[s] - sh)


def to_rest(bm, s):
    """Geometrie, die in der Auswahlpose modelliert wurde, in die Ruhepose des Arms zurückdrehen."""
    sh, _, _ = arm_points(s)
    bmesh.ops.rotate(bm, verts=list(bm.verts), cent=sh, matrix=selection_rot(s).inverted().to_matrix())


def selection_hand(s):
    sh, wr, _ = arm_points(s)
    return sh + selection_rot(s) @ (wr - sh)


# Blatt an der tatsächlichen linken Pfote ausrichten: Pfote greift den linken Rand im unteren Drittel,
# das Papier liegt knapp vor der Pfote (von ihr weg)
BOARD_C = (selection_hand(-1) + BOARD_U * (BOARD_W / 2 - 0.025) + BOARD_V * (BOARD_H * 0.18)
           - BOARD_N * 0.03)


def _paw_sample_points():
    """Punkte der rechten Pfote samt Bündchen in Ruhelage (für die Abstandsprüfung)."""
    bm = bmesh.new()
    build_paw(bm, 1)
    pts = [v.co.copy() for v in bm.verts][::3]
    bm.free()
    sh, wr, _ = arm_points(1)
    el = elbow_point(1)
    ax = (wr - el).normalized()
    side = ax.orthogonal().normalized()
    up = ax.cross(side)
    for f in (0.0, 0.35, 0.7):
        c = wr.lerp(el, f)
        for k in range(12):
            a = 2 * math.pi * k / 12
            pts.append(c + (side * math.cos(a) + up * math.sin(a)) * 0.056)
    return pts


def ik_right(W, pole):
    """Zwei-Knochen-IK für den rechten Arm: Handgelenk nach W, Ellbogen Richtung pole.
    Liefert (q1, q2, E) oder None; q1 dreht den Oberarm um die Schulter, q2 den Unterarm um E."""
    sh, wr, _ = arm_points(1)
    el = elbow_point(1)
    a, b = (el - sh).length, (wr - el).length
    dv = W - sh
    d = dv.length
    if d >= a + b - 0.005 or d <= abs(a - b) + 0.005:
        return None
    ax = dv / d
    ca = (a * a + d * d - b * b) / (2 * a * d)
    h = a * math.sqrt(max(0.0, 1 - ca * ca))
    pd = Vector(pole) - ax * Vector(pole).dot(ax)
    if pd.length < 1e-6:
        return None
    E = sh + ax * (a * ca) + pd.normalized() * h
    q1 = (el - sh).rotation_difference(E - sh)
    q2 = (q1 @ (wr - el)).rotation_difference(W - E)
    return q1, q2, E


def right_xf(p, sol):
    sh, _, _ = arm_points(1)
    q1, q2, E = sol
    p1 = sh + q1 @ (p - sh)
    return E + q2 @ (p1 - E)


def right_inv(p, sol):
    sh, _, _ = arm_points(1)
    q1, q2, E = sol
    p1 = E + q2.inverted() @ (p - E)
    return sh + q1.inverted() @ (p1 - sh)


RIGHT_SOL = None
PEN_DIR = None


def init_selection():
    """Schreibhand suchen: Pfote hält den Bleistift im Griff (wie sonst den Lenkradkranz),
    die Stiftspitze trifft das Blatt schräg, die Pfote bleibt vor dem Papier, Ellbogen hängt nach unten."""
    global PEN_TIP, RIGHT_SOL, PEN_DIR
    sh, wr, rim = arm_points(1)
    T = STEER_DIR.cross(Vector((1, 0, 0))).normalized()     # Griffachse der Pfote
    paw = _paw_sample_points()
    best = None
    poles = [Vector((0.7, 0.1, -1.0)), Vector((1.0, -0.2, -0.8)), Vector((0.4, 0.3, -1.0))]
    for xi in range(-10, 17):
        for yi in range(-12, 14):
            for zi in range(0, 26):
                W = Vector((xi * 0.01, yi * 0.01, 0.38 + zi * 0.01))
                if (W - BOARD_C).dot(BOARD_N) < 0.02:
                    continue
                for pole in poles:
                    sol = ik_right(W, pole)
                    if sol is None:
                        continue
                    G = right_xf(rim, sol)
                    A = (right_xf(rim + T, sol) - G).normalized()
                    an = A.dot(BOARD_N)
                    if abs(an) < 0.55:
                        continue
                    if an > 0:
                        A = -A
                        an = -an
                    t = (G - BOARD_C).dot(BOARD_N) / -an
                    if not (0.035 <= t <= 0.09):
                        continue
                    P = G + A * t
                    rel = P - BOARD_C
                    u, v = rel.dot(BOARD_U), rel.dot(BOARD_V)
                    if not (-BOARD_W / 2 + 0.03 <= u <= BOARD_W / 2 - 0.03 and -BOARD_H / 2 + 0.03 <= v <= BOARD_H / 2 - 0.05):
                        continue
                    score = W.z + 0.3 * abs(t - 0.05) - 0.2 * A.z
                    if best is not None and score >= best[0]:
                        continue
                    md = min((right_xf(pt, sol) - BOARD_C).dot(BOARD_N) for pt in paw)
                    if md < 0.012:
                        continue
                    best = (score, W, sol, P, A)
    _, W, RIGHT_SOL, P, PEN_DIR = best
    # Spitze auf die echte (gewellte) Papieroberfläche setzen, nicht auf die Mittelebene
    rel = P - BOARD_C
    S = sheet_point(rel.dot(BOARD_U) / BOARD_W, rel.dot(BOARD_V) / BOARD_H, 0.0012)
    offset = ((S + BOARD_N * 0.003) - P).dot(BOARD_N)       # wie weit die Oberfläche vor der Ebene liegt
    PEN_TIP = P + PEN_DIR * (offset / PEN_DIR.dot(BOARD_N))  # entlang der Stiftachse verschieben
    print(f"Schreibhand: Handgelenk {tuple(round(c, 3) for c in W)}, Ellbogen {tuple(round(c, 3) for c in RIGHT_SOL[2])}")


# ---------------------------------------------------------------------------
def build_kart():
    part("floor", lambda bm: g_box(bm, (0, -0.08, 0.10), (0.50, 1.30, 0.06), bevel=0.02),
         C["dunkelviolett"])

    # Nase: Loft aus Rechteck-Querschnitten, vorne stumpf
    def nose(bm):
        secs = [(0.45, 0.19, 0.10, 0.395), (0.55, 0.18, 0.10, 0.39), (0.85, 0.13, 0.10, 0.34), (1.00, 0.085, 0.11, 0.27)]
        g_loft(bm, [[(-hw, y, z0), (hw, y, z0), (hw, y, z1), (-hw, y, z1)] for y, hw, z0, z1 in secs])
    part("nose", nose, C["violett"])

    def stripe(bm):
        secs = [(0.45, 0.034, 0.395), (0.55, 0.032, 0.39), (0.85, 0.028, 0.34), (0.99, 0.022, 0.272)]
        g_loft(bm, [[(-hw, y, z - 0.002), (hw, y, z - 0.002), (hw, y, z + 0.008), (-hw, y, z + 0.008)]
                    for y, hw, z in secs])
    part("nose_stripe", stripe, C["lavendel"])

    # Seiten: dunkle Bleistifte mit Banner, hinten als „Auspuff“
    for s in (-1, 1):
        xc = PENCIL_X * s
        hexa = math.radians(30)

        def pencil_body(bm, xc=xc):
            g_loft(bm, [ring_xz(xc, y, PENCIL_Z, PENCIL_R, 6, hexa) for y in (PENCIL_BACK, PENCIL_FRONT)])
        part(f"pencil_{s}", pencil_body, C["stift"])

        def pencil_wood(bm, xc=xc):
            g_loft(bm, [ring_xz(xc, PENCIL_FRONT, PENCIL_Z, PENCIL_R, 6, hexa),
                        ring_xz(xc, PENCIL_FRONT + 0.20, PENCIL_Z, 0.018, 6, hexa)])
        part(f"pencil_wood_{s}", pencil_wood, mat=M_WOOD, wrap=True,
             uv=lambda lp, f, xc=xc: ((math.atan2(lp.vert.co.z - PENCIL_Z, lp.vert.co.x - xc) / (2 * math.pi)) % 1.0,
                                      max(0.0, min(1.0, (lp.vert.co.y - PENCIL_FRONT) / 0.20))))
        part(f"pencil_lead_{s}",
             lambda bm, xc=xc: g_cone(bm, (xc, PENCIL_FRONT + 0.195, PENCIL_Z), (xc, PENCIL_FRONT + 0.25, PENCIL_Z), 0.018, 0.0, 6),
             C["mine"])
        b = PENCIL_BACK
        part(f"pencil_ferrule_{s}",
             lambda bm, xc=xc: [g_cone(bm, (xc, y0, PENCIL_Z), (xc, y1, PENCIL_Z), rr, rr, 16)
                                for y0, y1, rr in ((b - 0.05, b + 0.005, 0.090), (b - 0.04, b - 0.032, 0.095), (b - 0.018, b - 0.01, 0.095))],
             C["chrom"], smooth=True)
        part(f"pencil_eraser_{s}",
             lambda bm, xc=xc: g_cone(bm, (xc, b - 0.115, PENCIL_Z), (xc, b - 0.045, PENCIL_Z), 0.08, 0.085, 16),
             C["radierer"], smooth=True)
        xf = xc + s * (PENCIL_R * math.cos(hexa) + 0.0015)
        H2 = PENCIL_R * 0.92
        L, y0, z0 = H2 * 4.0, -0.28, PENCIL_Z - H2 / 2
        part(f"banner_side_{s}",
             lambda bm, xf=xf: g_quad(bm, [(xf, y0, z0), (xf, y0 + L, z0), (xf, y0 + L, z0 + H2), (xf, y0, z0 + H2)]),
             mat=M_BANNER, normal_out=(s, 0, 0),
             uv=lambda lp, f, s=s: (((lp.vert.co.y - y0) / L) if s > 0 else ((y0 + L - lp.vert.co.y) / L),
                                    (lp.vert.co.z - z0) / H2))
        for ym in (0.05, -0.62):
            part(f"pencil_mount_{s}_{ym}", lambda bm, s=s, ym=ym: g_box(bm, (0.22 * s, ym, 0.15), (0.07, 0.12, 0.05)),
                 C["dunkelviolett"])

    # Achsen
    FY, FZ, RY, RZ = 0.55, 0.15, -0.55, 0.17
    part("axle_front", lambda bm: g_cone(bm, (-0.40, FY, FZ), (0.40, FY, FZ), 0.02, 0.02, 12), C["metall"], smooth=True)
    for s in (-1, 1):
        def front_susp(bm, s=s):
            g_box(bm, (0.395 * s, FY, FZ), (0.028, 0.06, 0.16), bevel=0.007)          # Achsschenkel
            for zi, zo in ((0.235, 0.215), (0.11, 0.09)):                             # Querlenker oben/unten
                for dy in (0.045, -0.045):
                    g_cone(bm, (0.335 * s, FY + dy, zi), (0.392 * s, FY, zo), 0.011, 0.011, 8)
                    g_ellipsoid(bm, (0.392 * s, FY, zo), (0.016, 0.016, 0.016), 8, 6)
        part(f"suspension_{s}", front_susp, C["lavendel"], smooth=False)
        part(f"stub_axle_{s}", lambda bm, s=s: [g_cone(bm, (0.33 * s, FY, FZ), (0.47 * s, FY, FZ), 0.022, 0.022, 14),
                                               g_cone(bm, (0.40 * s, FY, FZ), (0.412 * s, FY, FZ), 0.034, 0.034, 6)],
             C["chrom"], smooth=True)

    # Zwei alte Rundscheinwerfer links und rechts an der Nase
    YAX, ZAX = Vector((0, 1, 0)), Vector((0, 0, 1))
    for s in (-1, 1):
        Lc = Vector((0.215 * s, 0.80, 0.37))

        def lamp_body(bm, Lc=Lc):
            g_cone(bm, Lc - YAX * 0.135, Lc - YAX * 0.06, 0.03, 0.05, 18)            # hinterer Topf
            g_cone(bm, Lc - YAX * 0.062, Lc - YAX * 0.004, 0.05, 0.056, 18)          # vorderer Topf
            g_ellipsoid(bm, Lc - YAX * 0.135, (0.03, 0.02, 0.03), 12, 8)            # Rückkappe
        part(f"lamp_{s}", lamp_body, C["violett"], smooth=True)
        part(f"lamp_trim_{s}", lambda bm, Lc=Lc: [g_torus(bm, Lc, 0.055, 0.009, (0, 1, 0), 22, 6),
                                                 g_torus(bm, Lc - YAX * 0.061, 0.051, 0.005, (0, 1, 0), 20, 4)],
             C["chrom"], smooth=True)
        part(f"lamp_glass_{s}", lambda bm, Lc=Lc: g_cone(bm, Lc - YAX * 0.006, Lc + YAX * 0.006, 0.049, 0.045, 24),
             mat=M_LAMP, smooth=True,
             uv=lambda lp, f, Lc=Lc: ((lp.vert.co.x - Lc.x) / 0.1 + 0.5, (lp.vert.co.z - Lc.z) / 0.1 + 0.5))

        def lamp_mount(bm, s=s, Lc=Lc):
            g_box(bm, (0.165 * s, 0.72, Lc.z - 0.05), (0.07, 0.035, 0.022), bevel=0.005)   # Halter an der Nase
            g_cone(bm, Vector((0.2 * s, 0.72, Lc.z - 0.05)), Lc - YAX * 0.09 - ZAX * 0.02, 0.009, 0.009, 8)
        part(f"lamp_mount_{s}", lamp_mount, C["metall"])
    part("axle_rear", lambda bm: g_cone(bm, (-0.375, RY, RZ), (0.375, RY, RZ), 0.022, 0.022, 12), C["metall"], smooth=True)
    part("sprocket", lambda bm: g_cone(bm, (0.08, RY, RZ), (0.095, RY, RZ), 0.07, 0.07, 16), C["lavendel"])
    for s in (-1, 1):
        part(f"bearing_{s}", lambda bm, s=s: g_box(bm, (0.2 * s, RY, RZ), (0.05, 0.07, 0.07), bevel=0.008), C["dunkelviolett"])

    # Kühlergrill an der Nasenfront (Nase endet bei y=1.00, Breite ±0.085, Höhe 0.11..0.27)
    GY, GZ, GW, GH = 1.0, 0.19, 0.15, 0.13
    part("grille_frame", lambda bm: [g_box(bm, (0, GY + 0.006, GZ + GH / 2), (GW + 0.02, 0.016, 0.014), bevel=0.004),
                                     g_box(bm, (0, GY + 0.006, GZ - GH / 2), (GW + 0.02, 0.016, 0.014), bevel=0.004),
                                     g_box(bm, (GW / 2, GY + 0.006, GZ), (0.014, 0.016, GH + 0.02), bevel=0.004),
                                     g_box(bm, (-GW / 2, GY + 0.006, GZ), (0.014, 0.016, GH + 0.02), bevel=0.004)],
         C["chrom"])
    part("grille_back", lambda bm: g_box(bm, (0, GY + 0.002, GZ), (GW, 0.006, GH)), C["schwarz"])
    part("grille_slats", lambda bm: [g_box(bm, (x, GY + 0.007, GZ), (0.007, 0.01, GH - 0.006), bevel=0.002)
                                     for x in [GW * (i / 7 - 0.5) for i in range(1, 7)]], C["chrom"])
    part("grille_bar", lambda bm: g_box(bm, (0, GY + 0.012, GZ), (GW, 0.008, 0.012), bevel=0.003), C["lavendel"])
    part("grille_badge", lambda bm: g_cone(bm, (0, GY + 0.012, GZ), (0, GY + 0.022, GZ), 0.022, 0.02, 16),
         C["violett"], smooth=True)
    # Von vorn gesehen ist -X rechts: Grundstrich bei +X, Schrägstriche nach -X
    part("grille_badge_k", lambda bm: [g_box(bm, (0.006, GY + 0.023, GZ), (0.004, 0.004, 0.024)),
                                       g_box(bm, (-0.002, GY + 0.023, GZ + 0.006), (0.004, 0.004, 0.015),
                                             rot=Matrix.Rotation(math.radians(-45), 4, "Y")),
                                       g_box(bm, (-0.002, GY + 0.023, GZ - 0.006), (0.004, 0.004, 0.015),
                                             rot=Matrix.Rotation(math.radians(45), 4, "Y"))], C["lavendel"])
    part("dash_lip", lambda bm: g_box(bm, (0, 0.448, 0.397), (0.38, 0.016, 0.012), bevel=0.004), C["dunkelviolett"])
    part("column_foot", lambda bm: g_box(bm, (0, 0.41, 0.19), (0.05, 0.05, 0.13), bevel=0.006), C["metall"])

    # Sitz mit nach hinten geneigter Lehne
    part("seat_base", lambda bm: g_box(bm, (0, -0.21, 0.165), (0.36, 0.32, 0.07), bevel=0.02), C["sitz"])
    rot = Matrix.Rotation(math.radians(20), 4, "X")
    part("seat_back", lambda bm: g_box(bm, (0, -0.41, 0.42), (0.38, 0.06, 0.56), rot=rot, bevel=0.025), C["sitz"])
    part("headrest", lambda bm: g_box(bm, (0, -0.505, 0.66), (0.30, 0.07, 0.08), rot=rot, bevel=0.025), C["dunkelviolett"])
    for s in (-1, 1):
        part(f"seat_side_{s}", lambda bm, s=s: g_box(bm, (0.165 * s, -0.25, 0.24), (0.04, 0.34, 0.14), bevel=0.012),
             C["sitz"])

    # Motor
    part("engine", lambda bm: g_box(bm, (0, -0.58, 0.22), (0.32, 0.22, 0.17), bevel=0.02), C["metall"])
    part("engine_top", lambda bm: g_box(bm, (0, -0.58, 0.315), (0.24, 0.16, 0.03), bevel=0.008), C["lavendel"])

    build_crate()
    build_rear()

    # Lenksäule + Lenkrad
    part("column", lambda bm: g_cone(bm, COLUMN_BASE, WHEEL_C + STEER_DIR * 0.02, 0.015, 0.015, 8), C["metall"])
    part("steering_wheel", lambda bm: g_torus(bm, WHEEL_C, 0.085, 0.013, STEER_DIR, 28, 8),
         C["schwarz"], weights={"STEER": 1.0}, smooth=True)

    def spokes(bm):
        side = STEER_DIR.cross(Vector((1, 0, 0))).normalized()
        g_cone(bm, WHEEL_C - Vector((0.08, 0, 0)), WHEEL_C + Vector((0.08, 0, 0)), 0.008, 0.008, 6)
        g_cone(bm, WHEEL_C, WHEEL_C - side * 0.08, 0.008, 0.008, 6)
        g_cone(bm, WHEEL_C - STEER_DIR * 0.005, WHEEL_C + STEER_DIR * 0.02, 0.025, 0.025, 12)
    part("steering_spokes", spokes, C["lavendel"], weights={"STEER": 1.0})


def build_crate():
    """Kleine Holzkiste hinter der Sitzlehne, darin mehrere Planrollen."""
    CX, CY, CZ0 = 0.0, -0.65, 0.33          # Mitte, Boden der Kiste
    W, D, H = 0.36, 0.25, 0.14

    def planks(bm):
        g_box(bm, (CX, CY, CZ0 + 0.006), (W - 0.02, D - 0.02, 0.012))                    # Boden
        for row in range(2):
            z = CZ0 + 0.012 + row * (H / 2) + H / 4 - 0.006
            ph = H / 2 - 0.01
            g_box(bm, (CX, CY + D / 2 - 0.006, z), (W - 0.01, 0.012, ph))                # vorne
            g_box(bm, (CX, CY - D / 2 + 0.006, z), (W - 0.01, 0.012, ph))                # hinten
            g_box(bm, (CX + W / 2 - 0.006, CY, z), (0.012, D - 0.01, ph))                # rechts
            g_box(bm, (CX - W / 2 + 0.006, CY, z), (0.012, D - 0.01, ph))                # links
    part("crate_planks", planks, C["holz"])

    def posts(bm):
        for sx in (-1, 1):
            for sy in (-1, 1):
                g_box(bm, (CX + sx * (W / 2 - 0.008), CY + sy * (D / 2 - 0.008), CZ0 + H / 2 + 0.006),
                      (0.02, 0.02, H + 0.012), bevel=0.003)
        g_box(bm, (CX, CY - D / 2 - 0.002, CZ0 + H * 0.55), (W - 0.03, 0.006, 0.018))      # Querleiste hinten
    part("crate_posts", posts, C["holz_dunkel"])

    # Planrollen: (dx, dy, Radius, Länge, Neigung um X, Neigung um Y)
    # Drei große Planrollen, hochkant von oben hineingestellt, oben leicht zur Lehne geneigt
    rolls = [  # (x, y-Versatz zur Kistenmitte, Radius, Länge, Neigung um X, Neigung um Y)
        (-0.105, 0.05, 0.046, 0.36, -8, -5),
        (0.0, 0.045, 0.05, 0.40, -9, 1),
        (0.105, 0.05, 0.044, 0.34, -7, 6)]

    def roll_axis(x, dy, tx, ty):
        rot = Matrix.Rotation(math.radians(ty), 3, "Y") @ Matrix.Rotation(math.radians(tx), 3, "X")
        base = Vector((CX + x, CY + dy, CZ0 + 0.013))
        return base, rot @ Vector((0, 0, 1))

    def paper(bm):
        for x, dy, r, L, tx, ty in rolls:
            base, ax = roll_axis(x, dy, tx, ty)
            g_cone(bm, base, base + ax * L, r, r, 20)
    part("crate_rolls", paper, C["papier"], smooth=True)

    def ends(bm):
        for x, dy, r, L, tx, ty in rolls:
            base, ax = roll_axis(x, dy, tx, ty)
            top = base + ax * (L + 0.001)
            for rr in (0.85, 0.55, 0.25):                                             # Spirale oben
                g_torus(bm, top, r * rr, 0.0028, ax, 20, 4)
    part("crate_roll_ends", ends, C["blaupause"], smooth=True)

    def bands(bm):
        for x, dy, r, L, tx, ty in rolls:
            base, ax = roll_axis(x, dy, tx, ty)
            for f in (0.45, 0.8):
                c = base + ax * (L * f)
                g_cone(bm, c - ax * 0.009, c + ax * 0.009, r + 0.003, r + 0.003, 20)  # Gummibänder
    part("crate_roll_bands", bands, C["lavendel"], smooth=True)

def build_rear():
    """Heckschild mit Banner und Geodreieck-Spoiler auf zwei Streben."""
    # Streben: stehen auf Haltern am Motor und tragen das Geodreieck
    SY = -0.80                     # Y der Streben
    v = (-GEO["Y"] + SY) / GEO["H"]
    for s in (-1, 1):
        top = geo_point(0.5 + s * 0.15 / GEO["W"], v, top=False)
        bot = 0.26
        part(f"strut_{s}", lambda bm, s=s, top=top, bot=bot: g_box(bm, (0.15 * s, SY, (bot + top.z) / 2),
                                                                  (0.03, 0.035, top.z - bot + 0.01), bevel=0.006),
             C["violett"])
        part(f"rear_bracket_{s}", lambda bm, s=s: g_box(bm, (0.15 * s, -0.745, 0.29), (0.035, 0.11, 0.04)), C["metall"])
    part("strut_cross", lambda bm: g_box(bm, (0, SY, 0.27), (0.33, 0.03, 0.03), bevel=0.005), C["violett"])

    # Heckschild hinter den Streben, sichtbar angeschraubt
    PZ, PH, PW, PT = 0.37, 0.17, 0.46, 0.025
    PY = SY - 0.0175 - 0.006 - PT / 2        # Rückseite Strebe + Distanzscheibe + halbe Plattendicke
    part("rear_plate", lambda bm: g_box(bm, (0, PY, PZ), (PW, PT, PH), bevel=0.008), C["schwarz"])
    BY = PY - PT / 2 - 0.0015
    W3, H3 = 0.42, 0.105
    part("banner_rear",
         lambda bm: g_quad(bm, [(-W3 / 2, BY, PZ - H3 / 2), (W3 / 2, BY, PZ - H3 / 2),
                                (W3 / 2, BY, PZ + H3 / 2), (-W3 / 2, BY, PZ + H3 / 2)]),
         mat=M_BANNER, normal_out=(0, -1, 0),
         uv=lambda lp, f: ((lp.vert.co.x + W3 / 2) / W3, (lp.vert.co.z - (PZ - H3 / 2)) / H3))

    def bolts(bm):
        for s in (-1, 1):
            for dz in (-0.068, 0.068):
                c = Vector((0.15 * s, 0, PZ + dz))
                # Distanzscheibe zwischen Strebe und Schild
                g_cone(bm, Vector((c.x, SY - 0.0175, c.z)), Vector((c.x, PY + PT / 2, c.z)), 0.012, 0.012, 10)
                # Sechskant-Schraubenkopf auf der Rückseite
                g_cone(bm, Vector((c.x, PY - PT / 2, c.z)), Vector((c.x, PY - PT / 2 - 0.008, c.z)), 0.011, 0.011, 6)
                g_cone(bm, Vector((c.x, PY - PT / 2 - 0.008, c.z)), Vector((c.x, PY - PT / 2 - 0.0105, c.z)), 0.0085, 0.006, 6)
    part("plate_bolts", bolts, C["chrom"])

    def geodreieck(bm):
        tri = [(0.0, 0.0), (1.0, 0.0), (0.5, 1.0)]
        top = [bm.verts.new(geo_point(u, v_, True)) for u, v_ in tri]
        bot = [bm.verts.new(geo_point(u, v_, False)) for u, v_ in tri]
        bm.faces.new(top)
        bm.faces.new(list(reversed(bot)))
        for i in range(3):
            j = (i + 1) % 3
            bm.faces.new((bot[i], bot[j], top[j], top[i]))

    def geo_uv(lp, f):
        m = (Matrix.Translation((0, GEO["Y"], GEO["Z"])) @ Matrix.Rotation(math.radians(GEO["TILT"]), 4, "X")).inverted()
        p = m @ lp.vert.co
        return (p.x / GEO["W"] + 0.5, p.y / GEO["H"])
    part("geodreieck", geodreieck,
         face_mat=lambda f: M_PRINT if abs(f.normal.z) > 0.6 else M_PAL,
         face_color=lambda f: C["violett"], uv=geo_uv)


# ---------------------------------------------------------------------------
def build_paw(bm, s):
    """Pfote mit Handrücken, Ballen und vier gebogenen Fingern, die um den Lenkradkranz greifen."""
    sh, wr, rim = arm_points(s)
    A = STEER_DIR                                     # nach vorn (vom Fahrer weg)
    T = STEER_DIR.cross(Vector((1, 0, 0))).normalized()  # entlang des Kranzes
    R = Vector((s, 0, 0))                             # nach außen
    # Handfläche/Handrücken: abgeflachter Körper zwischen Handgelenk und Kranz
    frame = Matrix((R, T, A)).transposed().to_4x4()
    g_ellipsoid(bm, rim + R * 0.024 - A * 0.026, (0.020, 0.040, 0.034), 16, 10, rot=frame)
    # Übergang zum Handgelenk
    g_cone(bm, wr + A * 0.004, rim + R * 0.022 - A * 0.03, 0.03, 0.033, 12)
    # vier Finger: Kapseln entlang eines Bogens um den Kranz (außen -> vorne -> innen)
    tube_r = 0.013 + 0.0125
    for i, o in enumerate((-0.03, -0.01, 0.01, 0.03)):
        outer = i in (0, 3)
        rr = 0.0105 if outer else 0.0118
        a_end = 165 if outer else 185
        pts = []
        for k in range(9):
            ang = math.radians(-45 + (a_end + 45) * k / 8)
            pts.append(rim + T * o * (1.0 - 0.15 * k / 8) + (R * math.cos(ang) + A * math.sin(ang)) * tube_r)
        g_tube(bm, pts, lambda t, rr=rr: rr * (0.9 + 0.1 * math.sin(math.pi * t)) if t < 0.92
               else rr * math.sqrt(max(0.0, 1.0 - ((t - 0.92) / 0.08) ** 2)), rings=10, segs=8)
        # Fingerkuppe abrunden
        g_ellipsoid(bm, pts[-1], (rr, rr, rr), 8, 6)


def hand_bone_of(s):
    return "ARM_L" if s < 0 else "ARM_R"


def build_props():
    """Großer Papierplan (am linken Arm) und Bleistift (am rechten Arm), nur in der Auswahl sichtbar."""
    NU, NV = 10, 14

    def grid(bm, lift, flip):
        vs = [[bm.verts.new(sheet_point(i / NU - 0.5, j / NV - 0.5, lift)) for i in range(NU + 1)] for j in range(NV + 1)]
        for j in range(NV):
            for i in range(NU):
                q = (vs[j][i], vs[j][i + 1], vs[j + 1][i + 1], vs[j + 1][i])
                bm.faces.new(tuple(reversed(q)) if flip else q)

    def front(bm):
        grid(bm, 0.0012, False)
        to_rest(bm, -1)

    def back(bm):
        grid(bm, -0.0012, True)
        to_rest(bm, -1)

    def sheet_uv(lp, f):
        q = selection_rot(-1)
        sh, _, _ = arm_points(-1)
        pos = sh + q @ (lp.vert.co - sh)
        d = pos - BOARD_C
        return (d.dot(BOARD_U) / BOARD_W + 0.5, d.dot(BOARD_V) / BOARD_H + 0.5)
    part("prop_sheet", front, mat=M_PLAN, uv=sheet_uv, weights={"PLAN": 1.0}, smooth=True,
         normal_out=tuple(selection_rot(-1).inverted() @ BOARD_N))
    part("prop_sheet_back", back, C["papier"], weights={"PLAN": 1.0}, smooth=True,
         normal_out=tuple(selection_rot(-1).inverted() @ -BOARD_N))

    # Bleistift in der rechten Pfote, entlang der Griffachse, Spitze auf dem Papier
    d = PEN_DIR
    start = PEN_TIP - d * 0.13

    def back(bm):
        for v in bm.verts:
            v.co = right_inv(v.co, RIGHT_SOL)

    def pen(bm):
        g_cone(bm, start, PEN_TIP - d * 0.024, 0.0068, 0.0068, 6)
        back(bm)

    def pen_wood(bm):
        g_cone(bm, PEN_TIP - d * 0.024, PEN_TIP - d * 0.006, 0.0068, 0.0025, 6)
        back(bm)

    def pen_end(bm):
        g_cone(bm, start - d * 0.014, start, 0.0062, 0.0062, 8)
        g_cone(bm, PEN_TIP - d * 0.0065, PEN_TIP, 0.0025, 0.0, 6)
        back(bm)
    part("prop_pen", pen, C["violett"], weights={"PEN": 1.0})
    part("prop_pen_wood", pen_wood, C["holz"], weights={"PEN": 1.0})
    part("prop_pen_ends", pen_end, C["radierer"], weights={"PEN": 1.0})
    part("prop_pen_ferrule", lambda bm: [g_cone(bm, start, start + d * 0.012, 0.0072, 0.0072, 10), back(bm)],
         C["chrom"], weights={"PEN": 1.0})

def build_driver():
    body_w = lambda co: {"BODY": 1.0}
    # --- Hoodie-Jacke -------------------------------------------------------
    part("torso", lambda bm: g_ellipsoid(bm, (0, -0.22, 0.37), (0.165, 0.13, 0.175), 22, 14),
         C["hoodie"], weights=body_w, smooth=True)
    part("pocket", lambda bm: g_box(bm, (0, -0.102, 0.285), (0.17, 0.02, 0.075), bevel=0.008),
         C["hoodie_dunkel"], weights=body_w)
    part("pocket_trim", lambda bm: g_box(bm, (0, -0.091, 0.322), (0.17, 0.006, 0.008)),
         C["lavendel"], weights=body_w)
    part("zipper", lambda bm: g_box(bm, (0, -0.094, 0.40), (0.012, 0.012, 0.22)), C["lavendel"], weights=body_w)
    part("zipper_pull", lambda bm: g_box(bm, (0.0, -0.086, 0.47), (0.016, 0.008, 0.03)), C["chrom"], weights=body_w)
    for s in (-1, 1):
        part(f"placket_{s}", lambda bm, s=s: g_box(bm, (0.016 * s, -0.097, 0.40), (0.014, 0.01, 0.22)),
             C["hoodie_dunkel"], weights=body_w)
        part(f"string_{s}", lambda bm, s=s: g_cone(bm, (0.04 * s, -0.10, 0.51), (0.045 * s, -0.088, 0.41), 0.006, 0.006, 6),
             C["lavendel"], weights=body_w)
        part(f"aglet_{s}", lambda bm, s=s: g_ellipsoid(bm, (0.045 * s, -0.087, 0.405), (0.009, 0.009, 0.014), 8, 6),
             C["hell_lavendel"], weights=body_w, smooth=True)

    def k_letter(bm):
        o = Vector((-0.08, -0.108, 0.43))
        hgt, bar = 0.06, 0.01
        g_box(bm, o + Vector((0.02, 0, 0)), (bar, bar, hgt))
        for sign in (1, -1):
            g_box(bm, o + Vector((0.0, 0, sign * hgt * 0.25)), (hgt * 0.62, bar, bar),
                  rot=Matrix.Rotation(sign * math.radians(42), 4, "Y"))
    part("k_letter", k_letter, C["lavendel"], weights=body_w)
    part("collar", lambda bm: g_torus(bm, (0, -0.19, 0.53), 0.078, 0.032, (0, -0.25, 1), 22, 10),
         C["hoodie"], weights=body_w, smooth=True)
    part("collar_lining", lambda bm: g_torus(bm, (0, -0.19, 0.545), 0.062, 0.014, (0, -0.25, 1), 22, 6),
         C["dunkelviolett"], weights=body_w, smooth=True)
    part("hood", lambda bm: g_ellipsoid(bm, (0, -0.34, 0.49), (0.13, 0.075, 0.09), 16, 10),
         C["hoodie"], weights=body_w, smooth=True)
    part("neck", lambda bm: g_cone(bm, (0, -0.18, 0.50), (0, -0.17, 0.60), 0.045, 0.045, 12),
         C["haut_schatten"], weights={"HEAD": 1.0}, smooth=True)

    # Arme: Schulter -> Ellbogen -> Handgelenk, Pfoten am Lenkrad
    for s in (-1, 1):
        sh, wr, rim = arm_points(s)
        el = elbow_point(s)
        L = (wr - sh).length
        dv = (wr - el).normalized()
        hand_bone = "ARM_L" if s < 0 else "FORE_R"

        def arm_w(co, sh=sh, wr=wr, L=L, s=s):
            t = (co - sh).dot((wr - sh).normalized()) / L
            if s < 0:
                return lerp_w("BODY", "ARM_L", t / 0.2)
            if t < 0.3:
                return lerp_w("BODY", "ARM_R", t / 0.2)
            return lerp_w("ARM_R", "FORE_R", (t - 0.42) / 0.16)

        def sleeve(bm, sh=sh, el=el, wr=wr, dv=dv, s=s):
            bend = Vector((0.012 * s, 0.0, -0.012))
            path = [sh, sh.lerp(el, 0.5) + bend, el, el.lerp(wr, 0.5) + bend * 0.6, wr - dv * 0.02]

            def r_fn(t):
                base = 0.061 + (0.052 - 0.061) * t
                folds = 0.0045 * math.sin(math.pi * t * 7.0) ** 2 if t > 0.45 else 0.002 * math.sin(math.pi * t * 4.0) ** 2
                elbow = 0.004 * math.exp(-((t - 0.5) / 0.08) ** 2)
                return base + folds + elbow
            g_tube(bm, path, r_fn, rings=36, segs=16)
        part(f"sleeve_{s}", sleeve, C["hoodie"], weights=arm_w, smooth=True)
        du = (el - sh).normalized()
        part(f"sleeve_stripe_{s}", lambda bm, sh=sh, du=du: g_cone(bm, sh + du * 0.06, sh + du * 0.085, 0.0628, 0.0618, 16),
             C["lavendel"], weights=arm_w, smooth=True)
        part(f"shoulder_seam_{s}", lambda bm, sh=sh, du=du: g_torus(bm, sh + du * 0.012, 0.061, 0.004, du, 20, 4),
             C["hoodie_dunkel"], weights=body_w, smooth=True)

        def cuff(bm, wr=wr, dv=dv):
            g_cone(bm, wr - dv * 0.034, wr + dv * 0.006, 0.051, 0.047, 16)
            for k in range(4):
                c = wr - dv * (0.03 - k * 0.009)
                g_torus(bm, c, 0.049, 0.0035, dv, 18, 4)
        part(f"cuff_{s}", cuff, C["hoodie_dunkel"], weights={hand_bone: 1.0}, smooth=True)
        part(f"paw_{s}", lambda bm, s=s: build_paw(bm, s), C["haut"], weights={hand_bone: 1.0}, smooth=True)
        part(f"shoulder_{s}", lambda bm, sh=sh: g_ellipsoid(bm, sh, (0.064, 0.064, 0.064), 14, 8),
             C["hoodie"], weights=body_w, smooth=True)

    # Beine (schwarze Cargohose) und Arbeitsschuhe mit lila Sohle auf schräger Fußstütze
    FOOT_TILT = Matrix.Rotation(math.radians(35), 3, "X")

    def foot_xf(bm, x):
        """Schuh-Geometrie (modelliert flach) auf die Fußstütze kippen: Spitze nach oben."""
        bmesh.ops.rotate(bm, verts=list(bm.verts), cent=(x, 0.29, 0.13), matrix=FOOT_TILT)
        bmesh.ops.translate(bm, verts=list(bm.verts), vec=(0.0, 0.0, 0.10))

    part("footrest", lambda bm: g_box(bm, (0, 0.36, 0.255), (0.32, 0.17, 0.014),
                                      rot=Matrix.Rotation(math.radians(35), 4, "X"), bevel=0.004), C["metall"])
    part("footrest_stand", lambda bm: g_box(bm, (0, 0.39, 0.19), (0.2, 0.03, 0.13)), C["dunkelviolett"])
    for s in (-1, 1):
        x = 0.09 * s
        h = Vector((0.08 * s, -0.17, 0.21))
        k = Vector((0.095 * s, 0.08, 0.31))
        a = Vector((x, 0.235, 0.33))
        part(f"thigh_{s}", lambda bm, h=h, k=k: g_cone(bm, h, k, 0.065, 0.056, 12), C["schwarz"], smooth=True)
        part(f"knee_{s}", lambda bm, k=k: g_ellipsoid(bm, k, (0.057, 0.057, 0.057), 12, 8), C["schwarz"], smooth=True)
        dk = (k - a).normalized()
        hem = a + dk * 0.055                        # Hosensaum etwas über dem Schuh
        part(f"shin_{s}", lambda bm, k=k, hem=hem: g_cone(bm, k, hem, 0.053, 0.05, 14), C["schwarz"], smooth=True)

        def cuff_pants(bm, hem=hem, dk=dk):
            g_cone(bm, hem - dk * 0.012, hem + dk * 0.012, 0.054, 0.053, 16)        # Umschlag
            g_torus(bm, hem - dk * 0.012, 0.053, 0.005, dk, 16, 4)
            g_torus(bm, hem + dk * 0.012, 0.052, 0.004, dk, 16, 4)
        part(f"pants_hem_{s}", cuff_pants, C["hoodie_dunkel"], smooth=True)

        def sock(bm, a=a, hem=hem, dk=dk):
            g_cone(bm, a - dk * 0.01, hem, 0.041, 0.043, 14)
        part(f"sock_{s}", sock, C["mine"], smooth=True)
        part(f"sock_stripe_{s}", lambda bm, a=a, dk=dk: g_cone(bm, a + dk * 0.018, a + dk * 0.026, 0.0425, 0.0428, 14),
             C["lavendel"], smooth=True)

        def boot(bm, x=x):
            g_ellipsoid(bm, (x, 0.345, 0.188), (0.056, 0.088, 0.05), 16, 10)        # Oberleder
            g_cone(bm, (x, 0.30, 0.17), (x, 0.30, 0.245), 0.05, 0.046, 14)          # Knöchelteil
            foot_xf(bm, x)
        part(f"boot_{s}", boot, C["schwarz"], smooth=True)

        def toe(bm, x=x):
            g_ellipsoid(bm, (x, 0.398, 0.172), (0.052, 0.048, 0.04), 14, 8)          # Schutzkappe
            foot_xf(bm, x)
        part(f"boot_toe_{s}", toe, C["hoodie_dunkel"], smooth=True)

        def collar(bm, x=x):
            g_torus(bm, (x, 0.30, 0.243), 0.046, 0.011, (0, 0.15, 1), 16, 6)
            foot_xf(bm, x)
        part(f"boot_collar_{s}", collar, C["hoodie_dunkel"], smooth=True)

        def tongue(bm, x=x):
            g_box(bm, (x, 0.305, 0.252), (0.036, 0.014, 0.05), rot=Matrix.Rotation(math.radians(-18), 4, "X"), bevel=0.005)
            foot_xf(bm, x)
        part(f"boot_tongue_{s}", tongue, C["hoodie_dunkel"], smooth=True)

        def eyelets(bm, x=x):
            for yy in (0.318, 0.343, 0.368):
                zz = 0.188 + 0.05 * math.sqrt(max(0.0, 1 - ((yy - 0.345) / 0.088) ** 2))
                for sx in (-1, 1):
                    g_ellipsoid(bm, (x + sx * 0.026, yy, zz - 0.004), (0.005, 0.005, 0.005), 6, 4)
            foot_xf(bm, x)
        part(f"boot_eyelets_{s}", eyelets, C["chrom"], smooth=True)

        def laces(bm, x=x):
            for yy in (0.318, 0.343, 0.368):
                zz = 0.188 + 0.05 * math.sqrt(max(0.0, 1 - ((yy - 0.345) / 0.088) ** 2)) + 0.002
                g_box(bm, (x, yy, zz), (0.05, 0.008, 0.006))
            g_box(bm, (x, 0.268, 0.235), (0.02, 0.008, 0.03))                      # Schlaufe hinten
            foot_xf(bm, x)
        part(f"boot_laces_{s}", laces, C["lavendel"])

        def sole(bm, x=x):
            g_box(bm, (x, 0.348, 0.14), (0.116, 0.2, 0.028), bevel=0.011)            # dicke Sohle
            g_box(bm, (x, 0.282, 0.128), (0.108, 0.07, 0.016), bevel=0.005)          # Absatz
            for yy in (0.30, 0.34, 0.38, 0.42):                                      # Profilrillen
                g_box(bm, (x, yy, 0.124), (0.1, 0.012, 0.006))
            foot_xf(bm, x)
        part(f"boot_sole_{s}", sole, C["lavendel"])

        def welt(bm, x=x):
            g_box(bm, (x, 0.348, 0.155), (0.12, 0.204, 0.006), bevel=0.002)
            foot_xf(bm, x)
        part(f"boot_welt_{s}", welt, C["violett"])

    # --- Kopf ---------------------------------------------------------------
    def head_uv(lp, f):
        d = lp.vert.co - HEAD_C
        n = Vector((d.x / HEAD_SX, d.y, d.z)).normalized()
        lon = math.atan2(-n.x, n.y)
        lat = math.asin(max(-1.0, min(1.0, n.z)))
        return (0.5 + lon / (2 * math.pi), 0.5 + lat / math.pi)
    head_w = {"HEAD": 1.0}
    part("head", lambda bm: g_ellipsoid(bm, HEAD_C, (HEAD_R * HEAD_SX, HEAD_R, HEAD_R), 32, 20),
         mat=M_FACE, uv=head_uv, weights=head_w, smooth=True, wrap=True)

    # Haar-Schale: breiter Bob bis auf die Schultern, Enden nach innen, Gesicht frei
    prof = [Vector(p) for p in ((0.0, 1.10), (0.45, 1.04), (0.80, 0.84), (1.07, 0.48), (1.19, 0.06),
                                (1.25, -0.34), (1.28, -0.70), (1.18, -1.04))]
    ROWS, COLS = 18, 64

    def hair_shell(bm, inner):
        grid = {}
        for i in range(1, ROWS + 1):
            pr = catmull(prof, i / ROWS)
            for j in range(COLS):
                lon = -180.0 + 360.0 * j / COLS
                if (abs(lon) < 38 and pr.y < 0.74) or (abs(lon) < 66 and pr.y < 0.42):
                    continue
                h, dz = pr.x, pr.y
                h *= 1.0 + 0.035 * math.sin(math.radians(lon) * 7) + 0.07 * (i / ROWS) * abs(math.sin(math.radians(lon) * 12))
                if i == ROWS:
                    if j % 2 == 0:
                        dz -= 0.08 + 0.16 * ((j * 37) % 11) / 10.0
                        h -= 0.02 + 0.05 * ((j * 13) % 7) / 6.0
                    else:
                        dz += 0.04
                if inner:
                    h *= 0.955
                    dz = dz * 0.97 - 0.01
                grid[(i, j)] = bm.verts.new(hair_profile_point(lon, h, dz))
        top = catmull(prof, 0.0)
        pole = bm.verts.new(hair_profile_point(0, 0.0, top.y * (0.97 if inner else 1.0)))
        faces = []
        for j in range(COLS):
            a, b = grid.get((1, j)), grid.get((1, (j + 1) % COLS))
            if a and b:
                faces.append(bm.faces.new((pole, a, b)))
        for i in range(1, ROWS):
            for j in range(COLS):
                q = [grid.get((i, j)), grid.get((i, (j + 1) % COLS)),
                     grid.get((i + 1, (j + 1) % COLS)), grid.get((i + 1, j))]
                if all(q):
                    faces.append(bm.faces.new(q))
        if inner:
            bmesh.ops.reverse_faces(bm, faces=faces)

    def hair_color(f):
        dz = (f.calc_center_median().z - HEAD_C.z) / HEAD_R
        if dz < -0.92:
            return C["haar_spitze"]
        if dz < -0.55:
            return C["haar_mitte"]
        return C["haar"]

    def shell_both(bm):
        hair_shell(bm, False)
        hair_shell(bm, True)
    part("hair_shell", shell_both, face_color=hair_color, weights=head_w, smooth=True, normal_out=None)

    # Zottelige Deckhaar-Strähnen über der Schale (zufällig, aber reproduzierbar)
    rnd = random.Random(7)
    samples = [catmull(prof, k / 200) for k in range(201)]

    def h_at(dz):
        return min(samples, key=lambda q: abs(q.y - dz)).x

    def shaggy(bm):
        for ri, row_dz in enumerate((1.04, 0.92, 0.78, 0.38, -0.02, -0.42)):
            for lon in range(-180, 180, 11):
                lj = lon + rnd.uniform(-4, 4) + (5.5 if ri % 2 else 0.0)
                if abs(lj) < 72 and (row_dz < 0.74 or (abs(lj) < 48 and row_dz < 0.9) or abs(lj) < 30):
                    continue
                dz0 = row_dz + rnd.uniform(-0.07, 0.07)
                dz1 = dz0 - (rnd.uniform(0.3, 0.5) if row_dz > 0.85 else rnd.uniform(0.45, 0.8))
                if dz1 < -1.2:
                    dz1 = -1.2 - rnd.uniform(0.0, 0.18)
                h0 = h_at(dz0) * 1.01
                if rnd.random() < 0.22:   # kleine Strähne, die nach außen wippt
                    dz1 += 0.12
                    h1 = h_at(max(dz1, -1.0)) * 1.2 + 0.05
                else:                     # Großteil fällt leicht nach innen
                    h1 = h_at(max(dz1, -1.04)) * (0.95 + rnd.uniform(0.0, 0.05))
                p0 = hair_profile_point(lj, h0, dz0)
                p1 = hair_profile_point(lj + rnd.uniform(-7, 7), h1, dz1)
                r = rnd.uniform(0.045, 0.068)
                n = p0 - HEAD_C
                flat_cone(bm, p0, p1, r, n, squash=0.42, segs=6)
                flat_cone(bm, p0.lerp(p1, 0.45), p1, r * 0.62, n, squash=0.45, segs=6)
                flat_cone(bm, p0.lerp(p1, 0.72), p1, r * 0.38, n, squash=0.5, segs=6)
        # Haarwirbel am Scheitel
        for lon in range(0, 360, 24):
            lj = lon + rnd.uniform(-6, 6)
            p0 = hair_profile_point(lj, 0.08, 1.12)
            p1 = hair_profile_point(lj + 25, 0.62 + rnd.uniform(0, 0.12), 0.99)
            flat_cone(bm, p0, p1, 0.05, p0.lerp(p1, 0.5) - HEAD_C, squash=0.4, segs=6)
        g_ellipsoid(bm, hair_profile_point(0, 0.0, 1.115), (0.04, 0.04, 0.014), 12, 6)
        # abstehende Büschel oben auf dem Kopf
        for lon, dz in ((-150, 0.95), (-100, 0.85), (110, 0.9), (160, 0.95), (180, 0.7), (-60, 1.0), (70, 1.0)):
            p0 = hair_profile_point(lon, h_at(dz), dz)
            out = (p0 - HEAD_C).normalized()
            flat_cone(bm, p0 - out * 0.01, p0 + out * 0.035 + Vector((0, 0, 0.01)), 0.032, Vector((0, 0, 1)), squash=0.5, segs=6)

    part("hair_shaggy", shaggy, face_color=hair_color, weights=head_w, smooth=False)

    # Pony: drei große Partien bis an die Augen, dazwischen und an den Schläfen feinere Strähnen
    def curved_strand(bm, lon0, lat0, lon1, lat1, w, k0=1.11, k1=1.035, thick=0.32, segs=8, bend=0.0):
        pts = []
        for i in range(segs + 1):
            t = i / segs
            lon = lon0 + (lon1 - lon0) * t + bend * math.sin(math.pi * t)
            lat = lat0 + (lat1 - lat0) * t
            k = k0 + (k1 - k0) * t + 0.025 * math.sin(math.pi * t)
            pts.append(head_point(lon, lat, k))
        rings = []
        for i, c in enumerate(pts):
            t = i / segs
            tan = (pts[min(i + 1, segs)] - pts[max(i - 1, 0)]).normalized()
            n = (c - HEAD_C).normalized()
            side = tan.cross(n).normalized()
            n = side.cross(tan).normalized()
            wt = w * max(0.0, 1.0 - t) ** 0.75 * (0.85 + 0.15 * math.sin(math.pi * min(1.0, t * 2)))
            rings.append([c + side * wt * math.cos(a) + n * wt * thick * math.sin(a)
                          for a in (2 * math.pi * j / 8 for j in range(8))])
        rings[-1] = [pts[-1]] * 8
        g_loft(bm, rings, cap=False)

    bang_list = [
        # (lon0, lat0, lon1, lat1, breite, Biegung)
        (0, 74, 2, 1, 0.105, 3),        # Mitte, zwischen die Augen
        (-20, 72, -17, 11, 0.101, 5),   # Partie über dem rechten Auge (Bildseite links)
        (20, 72, 17, 11, 0.101, -5),    # Partie über dem linken Auge
        (-10, 70, -8, 16, 0.063, 2), (10, 70, 8, 16, 0.063, -2),
        (-36, 66, -40, 15, 0.077, -4), (36, 66, 40, 15, 0.077, 4),
        (-52, 58, -60, -6, 0.070, -3), (52, 58, 60, -6, 0.070, 3),
        (-46, 64, -50, 18, 0.077, -3), (46, 64, 50, 18, 0.077, 3),
        (-40, 70, -45, 22, 0.098, -3), (40, 70, 45, 22, 0.098, 3),
        (-50, 68, -54, 28, 0.098, -2), (50, 68, 54, 28, 0.098, 2),
        (-60, 62, -66, 12, 0.087, -2), (60, 62, 66, 12, 0.087, 2),
        (-68, 56, -73, 2, 0.077, -2), (68, 56, 73, 2, 0.077, 2),
        (-56, 50, -57, 26, 0.063, 0), (56, 50, 57, 26, 0.063, 0),
    ]

    def bangs_all(bm):
        for lon0, lat0, lon1, lat1, w, bend in bang_list:
            curved_strand(bm, lon0, lat0, lon1, lat1, w, bend=bend)
    part("bangs", bangs_all, C["haar"], weights=head_w, smooth=True)

    # Seitliche Strähnen vor den Ohren, die das Gesicht einrahmen
    side_locks = [(lon * s, h, dz, r) for s in (-1, 1)
                  for lon, h, dz, r in ((62, 1.22, -1.10, 0.06), (72, 1.30, -1.18, 0.065), (54, 1.05, -0.80, 0.05))]

    def side_strands(bm, part_=0):
        for lon, h, dz, r in side_locks:
            p0 = head_point(lon, 36, 1.06)
            p1 = hair_profile_point(lon, h, dz) + Vector((0, 0.06 * HEAD_R + 0.012, 0))
            n = (p0 - HEAD_C)
            if part_ == 0:
                flat_cone(bm, p0, p1, r, n, squash=0.5)
            elif part_ == 1:
                flat_cone(bm, p0.lerp(p1, 0.45), p1, r * 0.62, n, squash=0.5)
            else:
                flat_cone(bm, p0.lerp(p1, 0.7), p1, r * 0.36, n, squash=0.5)
    part("side_locks", side_strands, C["haar"], weights=head_w)
    part("side_locks_mid", lambda bm: side_strands(bm, 1), C["haar_mitte"], weights=head_w)
    part("side_locks_tip", lambda bm: side_strands(bm, 2), C["haar_spitze"], weights=head_w)

    def ahoge(bm):
        top = head_point(0, 80, 1.12)
        g_cone(bm, top, top + Vector((0.0, 0.03, 0.08)), 0.02, 0.008, 6)
        g_cone(bm, top + Vector((0.0, 0.03, 0.08)), top + Vector((0.0, 0.08, 0.1)), 0.009, 0.0, 6)
    part("ahoge", ahoge, C["haar"], weights=head_w)

    # Katzenohren mit Fell und Haarbüscheln an der Basis
    for s in (-1, 1):
        base = head_point(-40 * s, 52, 0.95)
        out = (base - HEAD_C).normalized()
        tip = base + (out + Vector((0.32 * s, 0.0, 0.55))).normalized() * 0.20
        fwd = Vector((0, 1, 0))
        d = tip - base
        zax = d.normalized()
        xax = (fwd - zax * fwd.dot(zax)).normalized()
        yax = zax.cross(xax)

        def ear(bm, b0, b1, r, sq, off, xax=xax, yax=yax, zax=zax):
            rotm = Matrix((xax, yax, zax)).transposed().to_4x4()
            m = Matrix.Translation((b0 + b1) / 2 + xax * off) @ rotm @ scale_m(sq, 1.0, 1.0)
            bmesh.ops.create_cone(bm, cap_ends=True, segments=4, radius1=r, radius2=0.0,
                                  depth=(b1 - b0).length, matrix=m)
        part(f"ear_{s}", lambda bm, base=base, tip=tip, ear=ear: ear(bm, base, tip, 0.09, 0.45, 0.0),
             C["haar"], weights=head_w)
        part(f"ear_inner_{s}",
             lambda bm, base=base, d=d, ear=ear: ear(bm, base + d * 0.14, base + d * 0.84, 0.062, 0.35, 0.017),
             C["hell_lavendel"], weights=head_w)

        def fur(bm, base=base, d=d, xax=xax, yax=yax, zax=zax):
            for k, ln in ((-1, 0.42), (0, 0.55), (1, 0.42), (-0.5, 0.30), (0.5, 0.30)):
                a = base + d * 0.14 + xax * 0.02 + yax * (k * 0.016)
                b = base + d * ln + xax * 0.03 + yax * (k * 0.022)
                g_cone(bm, a, b, 0.016, 0.003, 6)
            g_ellipsoid(bm, base + d * 0.16 + xax * 0.018, (0.03, 0.03, 0.03), 10, 6)
        part(f"ear_fur_{s}", fur, C["weiss"], weights=head_w, smooth=True)

        def ear_hair(bm, base=base, d=d, xax=xax, yax=yax, out=out):
            down = (out * 0.6 + Vector((0, 0, -1.0))).normalized()
            for kx, ky, ln in ((-1, -1, 0.07), (-1, 0, 0.08), (-1, 1, 0.07), (1, -1, 0.06), (1, 1, 0.06),
                               (0, -1.3, 0.075), (0, 1.3, 0.075), (-0.4, 0.0, 0.09)):
                a = base + d * 0.30 + xax * (kx * 0.03) + yax * (ky * 0.04)
                b = a + down * ln + yax * (ky * 0.03) + xax * (kx * 0.02)
                flat_cone(bm, a, b, 0.032, a - HEAD_C, squash=0.45, segs=6)
        part(f"ear_hair_{s}", ear_hair, C["haar"], weights=head_w)

    # Schwanz: buschig, nach rechts seitlich hochgebogen, helle Spitze
    tail_pts = [(0.10, -0.36, 0.26), (0.26, -0.44, 0.30), (0.37, -0.42, 0.44),
                (0.39, -0.32, 0.58), (0.33, -0.23, 0.66)]

    def tail_r(t):
        return 0.035 + 0.085 * math.sin(math.pi * min(1.0, t * 1.05) ** 0.75) if t < 0.999 else 0.0

    def tail_color(f):
        c = f.calc_center_median()
        tip = Vector(tail_pts[-1])
        return C["hell_lavendel"] if (c - tip).length < 0.10 else (C["haar_spitze"] if (c - tip).length < 0.17 else C["haar"])
    tbase = Vector(tail_pts[0])

    def tail_w(co):
        return lerp_w("BODY", "TAIL", (co - tbase).length / 0.18)
    part("tail", lambda bm: g_tube(bm, tail_pts, tail_r, rings=30, segs=14, jag=0.18),
         face_color=tail_color, weights=tail_w, smooth=True)


# ---------------------------------------------------------------------------
def g_revolve(bm, profile, segs):
    """Rotationskörper um die X-Achse; profile = geschlossene Liste (radius, x)."""
    rings = []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        rings.append([bm.verts.new((x, r * math.cos(a), r * math.sin(a))) for r, x in profile])
    n = len(profile)
    for i in range(segs):
        a, b = rings[i], rings[(i + 1) % segs]
        for j in range(n):
            bm.faces.new((a[j], a[(j + 1) % n], b[(j + 1) % n], b[j]))


def build_wheels():
    specs = [(-0.47, 0.55, 0.15, 0.12), (0.47, 0.55, 0.15, 0.12),
             (-0.45, -0.55, 0.17, 0.16), (0.45, -0.55, 0.17, 0.16)]
    for x, y, r, w in specs:
        name = ("wheel_front_" if y > 0 else "wheel_rear_") + ("left" if x < 0 else "right")
        so = 1.0 if x > 0 else -1.0          # Außenseite
        h = w / 2
        bm = bmesh.new()
        col = bm.faces.layers.int.new("col")
        smooth_l = bm.faces.layers.int.new("smooth")

        def add(color, fn, smooth=False):
            before = set(bm.faces)
            fn()
            for f in set(bm.faces) - before:
                f[col] = color if not callable(color) else color(f)
                f[smooth_l] = 1 if smooth else 0

        # Reifen: Flanken + Lauffläche mit zwei Umfangsrillen
        prof = [(0.64, -h), (0.80, -h - 0.004), (0.93, -h + 0.002), (0.985, -h + 0.012), (1.0, -h + 0.03),
                (1.0, -0.18 * w), (0.965, -0.17 * w), (0.965, -0.07 * w), (1.0, -0.06 * w),
                (1.0, 0.06 * w), (0.965, 0.07 * w), (0.965, 0.17 * w), (1.0, 0.18 * w),
                (1.0, h - 0.03), (0.985, h - 0.012), (0.93, h - 0.002), (0.80, h + 0.004), (0.64, h)]
        add(lambda f: C["reifen_flanke"] if abs(f.calc_center_median().x) > h - 0.012 else C["reifen"],
            lambda: g_revolve(bm, [(rr * r, xx) for rr, xx in prof], 30), smooth=True)
        # Profilblöcke, versetzt angeordnet
        def lugs():
            n = 22
            for k in range(n):
                a = 2 * math.pi * k / n
                rot = Matrix.Rotation(a, 4, "X")
                for xo in ((-0.32 * w, 0.115 * w) if k % 2 == 0 else (-0.115 * w, 0.32 * w)):
                    g_box(bm, rot @ Vector((xo, 0, r + 0.002)), (0.17 * w, 0.022, 0.012), rot=rot)
        add(C["reifen"], lugs)
        # Felge: Bett, vertiefte Schüssel, Chromhorn, fünf Speichen
        add(C["violett"], lambda: g_cone(bm, (-so * (h - 0.004), 0, 0), (so * (h - 0.036), 0, 0), 0.645 * r, 0.645 * r, 26))
        add(C["dunkelviolett"], lambda: g_cone(bm, (so * (h - 0.034), 0, 0), (so * (h - 0.028), 0, 0), 0.62 * r, 0.62 * r, 26))
        add(C["chrom"], lambda: g_torus(bm, (so * (h - 0.004), 0, 0), 0.625 * r, 0.011, (1, 0, 0), 26, 6), smooth=True)

        def spokes():
            for k in range(5):
                a = 2 * math.pi * k / 5
                rot = Matrix.Rotation(a, 4, "X")
                g_box(bm, rot @ Vector((so * (h - 0.018), 0, 0.39 * r)), (0.016, 0.03, 0.46 * r), rot=rot, bevel=0.004)
        add(C["lavendel"], spokes)
        # Nabe, Nabenkappe, Radmuttern, Ventil
        add(C["chrom"], lambda: g_cone(bm, (so * (h - 0.03), 0, 0), (so * (h + 0.006), 0, 0), 0.2 * r, 0.16 * r, 18), smooth=True)
        add(C["lavendel"], lambda: g_cone(bm, (so * (h + 0.006), 0, 0), (so * (h + 0.016), 0, 0), 0.1 * r, 0.05 * r, 14), smooth=True)

        def nuts():
            for k in range(5):
                a = 2 * math.pi * (k + 0.5) / 5
                yy, zz = 0.13 * r * math.cos(a), 0.13 * r * math.sin(a)
                g_cone(bm, (so * (h + 0.004), yy, zz), (so * (h + 0.013), yy, zz), 0.011, 0.011, 6)
            g_cone(bm, (so * (h - 0.03), 0.0, 0.56 * r), (so * (h - 0.006), 0.0, 0.565 * r), 0.006, 0.004, 6)   # Ventil
        add(C["chrom"], nuts)
        add(C["metall"], lambda: g_cone(bm, (-so * (h + 0.008), 0, 0), (-so * (h - 0.02), 0, 0), 0.12 * r, 0.12 * r, 14), smooth=True)

        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        uvl = bm.loops.layers.uv.verify()
        for f in bm.faces:
            f.smooth = bool(f[smooth_l])
            for lp in f.loops:
                lp[uvl].uv = palette_uv(f[col])
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(MATS[M_PAL])
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        ob.location = (x, y, r)
        ob["type"] = "wheel"


# ---------------------------------------------------------------------------
def build_armature():
    arm_data = bpy.data.armatures.new("KatiecaRig")
    arm = bpy.data.objects.new("KatiecaRig", arm_data)
    bpy.context.scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    eb = arm_data.edit_bones

    def bone(name, head, tail, parent=None):
        b = eb.new(name)
        b.head, b.tail = Vector(head), Vector(tail)
        if parent:
            b.parent = eb[parent]
        return b
    bone("ROOT", (0, -0.2, 0.05), (0, -0.2, 0.15))
    bone("BODY", (0, -0.22, 0.22), (0, -0.20, 0.52), "ROOT")
    bone("HEAD", (0, -0.17, 0.54), (0, -0.16, 0.94), "BODY")
    bone("STEER", WHEEL_C, WHEEL_C + STEER_DIR * 0.1, "ROOT")
    bone("TAIL", (0.10, -0.36, 0.26), (0.26, -0.44, 0.30), "BODY")
    sh, wr, _ = arm_points(-1)
    bone("ARM_L", sh, wr, "BODY")
    bone("PLAN", wr, wr + Vector((0, 0, 0.03)), "ARM_L")
    sh, wr, _ = arm_points(1)
    el = elbow_point(1)
    bone("ARM_R", sh, el, "BODY")
    bone("FORE_R", el, wr, "ARM_R")
    bone("PEN", wr, wr + Vector((0, 0, 0.03)), "FORE_R")
    bpy.ops.object.mode_set(mode="OBJECT")
    arm.select_set(False)
    return arm


def join_parts(arm):
    target = PARTS[0]
    with bpy.context.temp_override(active_object=target, object=target,
                                   selected_objects=PARTS, selected_editable_objects=PARTS):
        bpy.ops.object.join()
    target.name = "Katieca"
    target.data.name = "Katieca"
    target.parent = arm
    mod = target.modifiers.new("Armature", "ARMATURE")
    mod.object = arm
    return target


# ---------------------------------------------------------------------------
# Animation
def animate(arm):
    bpy.context.preferences.edit.keyframe_new_interpolation_type = "LINEAR"
    pb = arm.pose.bones
    for b in pb:
        b.rotation_mode = "QUATERNION"

    def local_q(bname, world_axis, deg):
        bone = arm.data.bones[bname]
        ax = bone.matrix_local.to_3x3().inverted() @ Vector(world_axis)
        return Quaternion(ax.normalized(), math.radians(deg))

    def pose(frame, props=False, **rots):
        """rots: BONE=[(achse, grad), ...]; props: Klemmbrett + Stift sichtbar."""
        for b in pb:
            q = Quaternion()
            for axis, deg in rots.get(b.name, []):
                q = local_q(b.name, axis, deg) @ q
            b.rotation_quaternion = q
            b.keyframe_insert("rotation_quaternion", frame=frame)
            if b.name in ("PLAN", "PEN"):
                sc_ = 1.0 if props else 0.001
                b.scale = (sc_, sc_, sc_)
                b.keyframe_insert("scale", frame=frame)

    Z, Y, X = (0, 0, 1), (0, 1, 0), (1, 0, 0)
    steer_ax = tuple(-STEER_DIR)
    sh_l, wr_l, rim_l = arm_points(-1)

    def arm_follow(deg, s=-1):
        sh_, _, rim_ = arm_points(s)
        q = Quaternion(Vector(steer_ax), math.radians(deg))
        new = WHEEL_C + q @ (rim_ - WHEEL_C)
        d = (rim_ - sh_).rotation_difference(new - sh_)
        return [(tuple(d.axis), math.degrees(d.angle))] if d.angle > 1e-4 else []

    def sel_arm(s, extra=()):
        q = selection_rot(s)
        return [(tuple(q.axis), math.degrees(q.angle))] + list(extra)

    hand_up = Vector((-0.36, -0.10, 0.74))
    raise_q = (wr_l - sh_l).rotation_difference(hand_up - sh_l)
    RAISE = (tuple(raise_q.axis), math.degrees(raise_q.angle))

    def wave(deg):
        return [RAISE, (Y, deg)]

    def steer(deg, head_extra=0.0):
        return dict(STEER=[(steer_ax, deg)], HEAD=[(Z, deg * 0.4 + head_extra)],
                    BODY=[(Y, -deg * 0.15)], TAIL=[(Z, -deg * 0.4)], ARM_L=arm_follow(deg, -1),
                    ARM_R=arm_follow(deg, 1))

    markers = []

    def mark(name, frame):
        markers.append((name, frame))

    # Lenken
    pose(1, **steer(35)); mark("left", 1)
    pose(11); mark("straight", 11)
    pose(21, **steer(-35)); mark("right", 21)
    # Rückwärts (Kopf dreht nach hinten)
    pose(25, **steer(35, 55)); mark("backpedal-left", 25)
    pose(30, HEAD=[(Z, 70)]); mark("backpedal", 30)
    pose(35, **steer(-35, 55)); mark("backpedal-right", 35)
    # Sprung
    pose(40); mark("start-jump", 40)
    pose(44, HEAD=[(X, 12)], TAIL=[(X, 25)]); mark("start-jump-loop", 44)
    pose(48, HEAD=[(X, 12)], TAIL=[(X, 25)]); mark("end-jump", 48)
    # Sieg: Kopf wiegen, Schwanz wedeln, mit der linken Pfote winken
    pose(55); mark("start-winning", 55)
    pose(63, HEAD=[(Y, 12)], TAIL=[(Z, 25)], BODY=[(Y, 4)], ARM_L=wave(22)); mark("start-winning-loop", 63)
    f = 63
    for i in range(5):
        f += 4
        sgn = -1 if i % 2 == 0 else 1
        pose(f, HEAD=[(Y, 12 * sgn)], TAIL=[(Z, 25 * sgn)], BODY=[(Y, 4 * sgn)], ARM_L=wave(22 * sgn))
    pose(f, HEAD=[(Y, 12)], TAIL=[(Z, 25)], BODY=[(Y, 4)], ARM_L=wave(22)); mark("end-winning", f)
    pose(91); mark("end-winning-straight", 91)
    # Niederlage: Kopf hängen lassen
    pose(95); mark("start-losing", 95)
    pose(103, HEAD=[(X, -22)], TAIL=[(X, -20)], BODY=[(X, -6)]); mark("start-losing-loop", 103)
    for i, fr in enumerate((108, 113, 118)):
        sgn = -1 if i % 2 == 0 else 1
        pose(fr, HEAD=[(X, -22), (Z, 8 * sgn)], TAIL=[(X, -20)], BODY=[(X, -6)])
    pose(123, HEAD=[(X, -22)], TAIL=[(X, -20)], BODY=[(X, -6)]); mark("end-losing", 123)
    pose(131); mark("end-losing-straight", 131)
    # Auswahlbildschirm: Plan halten, darauf schreiben, Schwanz wedelt
    q1, q2, E = RIGHT_SOL
    q1i = q1.inverted()
    up_r = [(tuple(q1.axis), math.degrees(q1.angle))]

    def fore_r(k):
        # Unterarm-Drehung in Ruhelage-Achsen (Elternknochen ist um q1 gedreht)
        base = (tuple(q1i @ q2.axis), math.degrees(q2.angle))
        # Zeichenbewegung: kleine Drehung um die Blattnormale (Stift gleitet über das Papier)
        return [base, (tuple(q1i @ BOARD_N), 5.0 * math.sin(k * 1.9))]

    def sel(frame, k):
        pose(frame, props=True,
             ARM_L=sel_arm(-1), ARM_R=up_r, FORE_R=fore_r(k),
             HEAD=[(X, -10), (Y, 6 * math.sin(k * 0.7))],
             TAIL=[(Z, 20 * math.sin(k * 1.1))])
    fr = 135
    sel(fr, 0); mark("selection-start", fr)
    for i in range(1, 12):
        fr += 5
        sel(fr, i if i < 11 else 0)     # letzte Pose = erste -> nahtloser Loop
    mark("selection-end", fr)

    sc = bpy.context.scene
    for name, frame in markers:
        sc.timeline_markers.new(name, frame=frame)
    sc.frame_start = 1
    sc.frame_end = fr
    sc.frame_set(11)


# ---------------------------------------------------------------------------
def add_specials(arm):
    for s in (-1, 1):
        e = bpy.data.objects.new(f"nitro_{'left' if s < 0 else 'right'}", None)
        e.location = (PENCIL_X * s, PENCIL_BACK - 0.13, PENCIL_Z)
        e["type"] = "nitro-emitter"
        bpy.context.scene.collection.objects.link(e)
    for s in (-1, 1):
        ld = bpy.data.lights.new(f"headlight_{s}", "SPOT")
        ld.energy = 0.75
        ld.shadow_soft_size = 2.5
        ld.spot_size = 0.873
        ld.spot_blend = 0.333
        ld.color = (1.0, 0.5, 0.78)
        lo = bpy.data.objects.new(f"headlight_{'left' if s < 0 else 'right'}", ld)
        lo.location = (0.215 * s, 0.815, 0.37)
        lo.rotation_euler = (math.pi / 2, 0.0, 0.0)      # Spot zeigt nach vorn (+Y)
        lo["type"] = "auto-headlight"
        bpy.context.scene.collection.objects.link(lo)
    hat = bpy.data.objects.new("hat", None)
    bpy.context.scene.collection.objects.link(hat)
    hat["type"] = "hat"
    hat.parent = arm
    hat.parent_type = "BONE"
    hat.parent_bone = "HEAD"
    bpy.context.view_layer.update()
    hat.matrix_world = Matrix.Translation((0.0, -0.17, 0.93))
    hat.empty_display_size = 0.08


def scene_props():
    sc = bpy.context.scene
    props = {
        "is_stk_kart": "true", "code": "katieca", "name": "Katieca",
        "kart_version": 3, "export_version": 3, "color": "185 128 248",
        "shadow": "katieca_shadow.png", "icon": "katieca_icon.png",
        "minimap_icon": "katieca_map_icon.png", "group": "standard",
        "engine_sfx": "small", "skid_sound": "default", "karttype": "light",
        "center_shift": 0.0, "kartLean": "", "exhaust_xml": "",
        "use_custom_properties": "true", "custom_copy_texture": "true",
        "custom_delete_old_file": "false", "custom_analyse_texture": "false",
    }
    for k, v in props.items():
        sc[k] = v


def main():
    reset_scene()
    init_selection()
    MATS.extend([
        make_material("katieca_palette", "katieca_palette.png", closest=True),
        make_material("katieca_face", "katieca_face.png"),
        make_material("katieca_banner", "katieca_banner.png"),
        make_material("katieca_geodreieck", "katieca_geodreieck.png"),
        make_material("katieca_wood", "katieca_wood.png"),
        make_material("katieca_lamp", "katieca_lamp.png", stk_shader="unlit"),
        make_material("katieca_plan", "katieca_plan.png"),
    ])
    build_kart()
    build_driver()
    build_props()
    arm = build_armature()
    body = join_parts(arm)
    build_wheels()
    animate(arm)
    add_specials(arm)
    scene_props()
    tris = sum(len(p.vertices) - 2 for p in body.data.polygons)
    print(f"Katieca: {len(body.data.vertices)} Vertices, ~{tris} Dreiecke")
    bpy.ops.wm.save_as_mainfile(filepath=BLEND)
    print("Gespeichert:", BLEND)


main()
