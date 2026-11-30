# SPDX-License-Identifier: GPL-3.0-or-later
"""Logica: linee, punti (empty), generazione dalla curva, inserimento."""

import bpy
from mathutils import Matrix, Quaternion, Vector
from mathutils.geometry import interpolate_bezier

from . import nodes

ROOT_COLLECTION = "SICIM_Linee"
Z = Vector((0.0, 0.0, 1.0))
X = Vector((1.0, 0.0, 0.0))


# ---------------------------------------------------------------- utilita'

def is_line(ob):
    return ob is not None and ob.type == "MESH" and ob.sicim_linea.is_linea


def line_modifier(line):
    for m in line.modifiers:
        if m.type == "NODES" and m.node_group and m.node_group.name.startswith(nodes.GROUP_PREFIX):
            return m
    return None


def line_group(line):
    m = line_modifier(line) if line else None
    return m.node_group if m else None


def line_points_collection(line):
    ng = line_group(line)
    nd = ng.nodes.get("PAR_punti") if ng else None
    return nd.inputs["Collection"].default_value if nd else None


def all_lines(scene):
    return [ob for ob in scene.objects if is_line(ob)]


def line_of_point(ob, scene):
    if ob is None or ob.type != "EMPTY":
        return None
    for line in all_lines(scene):
        col = line_points_collection(line)
        if col and ob.name in col.objects:
            return line
    return None


def active_line(context):
    ob = context.active_object
    if is_line(ob):
        return ob
    return line_of_point(ob, context.scene)


def points(line):
    col = line_points_collection(line)
    if not col:
        return []
    # stesso ordine usato da Collection Info (per nome)
    return sorted((o for o in col.objects if o.type == "EMPTY"), key=lambda o: o.name)


def point_name(line, i):
    return f"{line.name}_P{i:03d}"


def renumber(line, ordered):
    """Rinomina gli empty nell'ordine dato (due passaggi per evitare conflitti)."""
    for i, ob in enumerate(ordered):
        ob.name = f"__sl_tmp_{i:04d}"
    for i, ob in enumerate(ordered):
        ob.name = point_name(line, i)


def _root_collection(scene):
    col = bpy.data.collections.get(ROOT_COLLECTION)
    if col is None:
        col = bpy.data.collections.new(ROOT_COLLECTION)
    if col.name not in scene.collection.children:
        scene.collection.children.link(col)
    return col


def _default_material(name, color):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name)
        mat.diffuse_color = color
    return mat


# ---------------------------------------------------------------- frame dalla curva

def _perp(ref, t):
    v = ref - t * ref.dot(t)
    return v.normalized() if v.length > 1e-6 else None


def curve_frames(curve_ob):
    """Per ogni punto di controllo della prima spline restituisce
    (posizione, tangente, larghezza, raggio) in coordinate mondo.
    La direzione della larghezza segue la normale della curva (Minimum Twist
    o Z Up, come impostato sulla curva) ruotata del tilt del punto."""
    sp = curve_ob.data.splines[0]
    mw = curve_ob.matrix_world
    m3 = mw.to_3x3()
    cps = []
    if sp.type == "BEZIER":
        for p in sp.bezier_points:
            cps.append((mw @ p.co, mw @ p.handle_left, mw @ p.handle_right, p.tilt, p.radius))
    else:
        for p in sp.points:
            co = mw @ p.co.xyz
            cps.append((co, co, co, p.tilt, p.radius))
    n = len(cps)
    if n < 2:
        return [(cps[0][0], Vector((0, 1, 0)), X.copy(), cps[0][4])] if cps else []

    # campionamento denso per il trasporto parallelo
    dense, cp_at = [], {}
    for i in range(n - 1):
        a, b = cps[i], cps[i + 1]
        if sp.type == "BEZIER":
            seg = interpolate_bezier(a[0], a[2], b[1], b[0], 24)
        else:
            seg = [a[0].lerp(b[0], k / 23) for k in range(24)]
        cp_at[len(dense)] = i
        dense.extend(seg[:-1])
    cp_at[len(dense)] = n - 1
    dense.append(cps[-1][0])

    def dense_tan(k):
        a = dense[max(k - 1, 0)]
        b = dense[min(k + 1, len(dense) - 1)]
        v = b - a
        return v.normalized() if v.length > 1e-9 else Vector((0, 1, 0))

    tans = [dense_tan(k) for k in range(len(dense))]
    # tangente esatta sui punti Bezier, dalle maniglie
    if sp.type == "BEZIER":
        for k, i in cp_at.items():
            h = cps[i][2] - cps[i][1]
            if h.length > 1e-9:
                tans[k] = h.normalized()

    z_up = curve_ob.data.twist_mode == "Z_UP"
    norms = []
    nrm = _perp(Z, tans[0]) or _perp(X, tans[0])
    for k, t in enumerate(tans):
        if z_up:
            nrm = _perp(Z, t) or _perp(X, t)
        elif k > 0:
            nrm = tans[k - 1].rotation_difference(t) @ nrm
            nrm = _perp(nrm, t) or _perp(Z, t) or _perp(X, t)
        norms.append(nrm)

    out = []
    for k, i in sorted(cp_at.items(), key=lambda it: it[1]):
        t = tans[k]
        w = Quaternion(t, cps[i][3]) @ norms[k]
        out.append((cps[i][0], t, w.normalized(), cps[i][4]))
    return out


def frame_matrix(pos, tan, width):
    """Empty: X = larghezza del nastro, Y = direzione di marcia, Z = faccia."""
    x = width.normalized()
    y = tan.normalized()
    x = (x - y * x.dot(y)).normalized()
    z = x.cross(y).normalized()
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = pos
    return m


# ---------------------------------------------------------------- punti

def _new_point(line, col, name):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = "ARROWS"
    e.empty_display_size = 0.4
    e.lock_scale = (True, True, True)
    e.sicim_linea.is_punto = True
    col.objects.link(e)
    return e


def _apply(e, mat, scale_xy):
    loc, rot, _ = mat.decompose()
    e.matrix_world = Matrix.LocRotScale(loc, rot, Vector((scale_xy[0], scale_xy[1], 1.0)))


def generate_points(line, curve_ob, keep_scale=True, keep_rotation=False):
    """Crea o aggiorna un empty per ogni punto di controllo della curva.
    Gli empty esistenti vengono riusati per indice (animazioni comprese)."""
    col = line_points_collection(line)
    frames = curve_frames(curve_ob)
    old = points(line)
    result = []
    for i, (pos, tan, width, radius) in enumerate(frames):
        mat = frame_matrix(pos, tan, width)
        if i < len(old):
            e = old[i]
            sx, sy = (e.scale.x, e.scale.y) if keep_scale else (radius, 1.0)
            if keep_rotation:
                rot = e.matrix_world.to_quaternion()
                mat = Matrix.LocRotScale(pos, rot, Vector((1, 1, 1)))
            _apply(e, mat, (sx, sy))
        else:
            e = _new_point(line, col, f"__sl_new_{i:04d}")
            _apply(e, mat, (radius, 1.0))
        result.append(e)
    for e in old[len(frames):]:
        bpy.data.objects.remove(e, do_unlink=True)
    renumber(line, result)
    return result


def _handles(pts, i):
    """Maniglie destra/sinistra come le calcola il node group."""
    n = len(pts)
    p = pts[i].matrix_world.translation
    prev = pts[max(i - 1, 0)].matrix_world.translation
    nxt = pts[min(i + 1, n - 1)].matrix_world.translation
    d = nxt - prev
    d = d.normalized() if d.length > 1e-9 else Vector((0, 0, 0))
    k = pts[i].scale.y * nodes.HANDLE_K
    return p - d * (p - prev).length * k, p + d * (nxt - p).length * k


def insert_after(line, ob):
    pts = points(line)
    i = pts.index(ob)
    col = line_points_collection(line)
    e = _new_point(line, col, "__sl_ins")
    if i < len(pts) - 1:
        a, b = pts[i], pts[i + 1]
        _, a_r = _handles(pts, i)
        b_l, _ = _handles(pts, i + 1)
        pos = interpolate_bezier(a.matrix_world.translation, a_r, b_l, b.matrix_world.translation, 3)[1]
        rot = a.matrix_world.to_quaternion().slerp(b.matrix_world.to_quaternion(), 0.5)
        sx = (a.scale.x + b.scale.x) / 2
        sy = (a.scale.y + b.scale.y) / 2
    else:
        a = pts[i]
        step = (a.matrix_world.translation - pts[i - 1].matrix_world.translation).length if i > 0 else 1.0
        y_axis = a.matrix_world.to_3x3().col[1].normalized()
        pos = a.matrix_world.translation + y_axis * step * 0.5
        rot = a.matrix_world.to_quaternion()
        sx, sy = a.scale.x, a.scale.y
    e.matrix_world = Matrix.LocRotScale(pos, rot, Vector((sx, sy, 1.0)))
    pts.insert(i + 1, e)
    renumber(line, pts)
    return e


def remove_points(line, obs):
    pts = points(line)
    keep = [p for p in pts if p not in obs]
    if len(keep) < 2:
        return False
    for p in obs:
        bpy.data.objects.remove(p, do_unlink=True)
    renumber(line, keep)
    return True


# ---------------------------------------------------------------- linee

def create_line(context, curve_ob, name="SICIM_Linea"):
    scene = context.scene
    root = _root_collection(scene)
    me = bpy.data.meshes.new(name)
    line = bpy.data.objects.new(name, me)
    root.objects.link(line)
    line.sicim_linea.is_linea = True
    line.sicim_linea.sorgente = curve_ob
    line.lock_location = line.lock_rotation = line.lock_scale = (True, True, True)

    col = bpy.data.collections.new(f"{line.name}_Punti")
    root.children.link(col)

    ng = bpy.data.node_groups.new(nodes.GROUP_PREFIX + line.name, "GeometryNodeTree")
    est = bpy.data.materials.get("Esterno") or _default_material("SICIM_Esterno", (0.05, 0.25, 0.6, 1))
    inte = bpy.data.materials.get("Interno") or _default_material("SICIM_Interno", (0.8, 0.8, 0.8, 1))
    nodes.build(ng, col, est, inte)
    mod = line.modifiers.new("SICIM Linea", "NODES")
    mod.node_group = ng
    line.data.materials.append(est)
    line.data.materials.append(inte)

    generate_points(line, curve_ob, keep_scale=False)
    return line


def duplicate_settings(src, dst):
    nodes.restore(line_group(dst), {k: v for k, v in nodes.snapshot(line_group(src)).items() if k != "punti"})


def delete_line(line):
    col = line_points_collection(line)
    ng = line_group(line)
    if col:
        for o in list(col.objects):
            bpy.data.objects.remove(o, do_unlink=True)
        bpy.data.collections.remove(col)
    me = line.data
    bpy.data.objects.remove(line, do_unlink=True)
    if me and me.users == 0:
        bpy.data.meshes.remove(me)
    if ng and ng.users == 0:
        bpy.data.node_groups.remove(ng)


SPEED_PRESETS = {
    "LINEARE": [((0.0, 0.0), "AUTO"), ((1.0, 1.0), "AUTO")],
    "EASE": [((0.0, 0.0), "AUTO"), ((0.3, 0.12), "AUTO"), ((0.7, 0.88), "AUTO"), ((1.0, 1.0), "AUTO")],
    "VELOCE_LENTO": [((0.0, 0.0), "AUTO"), ((0.3, 0.75), "AUTO"), ((1.0, 1.0), "AUTO")],
    "LENTO_VELOCE": [((0.0, 0.0), "AUTO"), ((0.7, 0.25), "AUTO"), ((1.0, 1.0), "AUTO")],
}
