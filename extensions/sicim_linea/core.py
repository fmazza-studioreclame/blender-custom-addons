# SPDX-License-Identifier: GPL-3.0-or-later
"""Logica: linee, punti (empty), generazione dalla curva, inserimento."""

import math

import bpy
from bpy.app.handlers import persistent
from mathutils import Matrix, Quaternion, Vector
from mathutils.geometry import interpolate_bezier

from . import nodes

ROOT_COLLECTION = "SICIM_Linee"
FREE_KEY = "sicim_dir_libera"   # proprieta' ID sull'empty: direzione libera (estremita')
ROT_MODE = "ZXY"                # con questo ordine Euler la componente Z e' la torsione locale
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
    if ob is not None and ob.get(END_KEY) and is_line(ob.parent):
        return ob.parent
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


def curve_frames(curve_ob, mw=None):
    """Per ogni punto di controllo della prima spline restituisce
    (posizione, tangente, larghezza, raggio) in coordinate mondo.
    La direzione della larghezza segue la normale della curva (Minimum Twist
    o Z Up, come impostato sulla curva) ruotata del tilt del punto."""
    sp = curve_ob.data.splines[0]
    mw = curve_ob.matrix_world if mw is None else mw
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
    """Empty: X = larghezza del nastro, Z = direzione di marcia (la freccia), Y = faccia."""
    z = tan.normalized()
    x = width.normalized()
    x = (x - z * x.dot(z)).normalized()
    y = z.cross(x).normalized()
    m = Matrix((x, y, z)).transposed().to_4x4()
    m.translation = pos
    return m


# ---------------------------------------------------------------- punti

def is_free(e):
    return bool(e.get(FREE_KEY, False))


def set_free(e, free):
    """Punto a direzione libera: si ruota in ogni direzione e l'asse Z (la freccia)
    decide la direzione della curva. Altrimenti l'addon lo allinea alla curva e
    resta libera solo la torsione (rotazione attorno a Z)."""
    e[FREE_KEY] = bool(free)
    e.rotation_mode = ROT_MODE
    e.lock_rotation = (False, False, False) if free else (True, True, False)
    e.empty_display_type = "SINGLE_ARROW" if free else "ARROWS"


def _new_point(line, col, name):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = "ARROWS"
    e.empty_display_size = 0.4
    e.lock_scale = (True, True, False)  # solo Z: S scala le maniglie
    e.show_in_front = True              # visibile e selezionabile anche dietro il nastro
    e.sicim_linea.is_punto = True
    col.objects.link(e)
    set_free(e, False)
    return e


def _mark_ends(pts):
    """Le estremita' sono libere, i punti intermedi seguono la curva."""
    for i, e in enumerate(pts):
        if i in (0, len(pts) - 1):
            if FREE_KEY not in e or not is_free(e):
                set_free(e, True)
        elif FREE_KEY not in e:
            set_free(e, False)


def _apply(e, mat, scale_xz):
    loc, rot, _ = mat.decompose()
    e.matrix_world = Matrix.LocRotScale(loc, rot, Vector((scale_xz[0], 1.0, scale_xz[1])))


def generate_points(line, curve_ob, keep_scale=True, keep_rotation=False):
    """Crea o aggiorna un empty per ogni punto di controllo della curva.
    Gli empty esistenti vengono riusati per indice (animazioni comprese)."""
    if is_bound(line):
        return sync_bound(line, twists(line), reset_scale=not keep_scale)
    col = line_points_collection(line)
    frames = curve_frames(curve_ob)
    old = points(line)
    result = []
    for i, (pos, tan, width, radius) in enumerate(frames):
        mat = frame_matrix(pos, tan, width)
        if i < len(old):
            e = old[i]
            sx, sy = (e.scale.x, e.scale.z) if keep_scale else (radius, 1.0)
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
    for e in result[1:-1]:
        if is_free(e) and not keep_rotation:
            set_free(e, False)
    _mark_ends(result)
    align_line(line, force=True)
    return result


def can_reset(line):
    src = line.sicim_linea.sorgente
    if src is None or src.type != "CURVE" or not src.data.splines:
        return False, "La linea non ha una curva sorgente"
    sp = src.data.splines[0]
    n = len(sp.bezier_points) if sp.type == "BEZIER" else len(sp.points)
    if n != len(points(line)):
        return False, f"La curva ha {n} punti, la linea {len(points(line))}: usa Rigenera punti"
    return True, ""


def reset_points(line, obs, reset_scale=False):
    """Riporta gli empty indicati alla posizione/rotazione che hanno sulla curva sorgente."""
    ok, _ = can_reset(line)
    if not ok:
        return 0
    frames = curve_frames(line.sicim_linea.sorgente)
    pts = points(line)
    count = 0
    for i, e in enumerate(pts):
        if e not in obs:
            continue
        pos, tan, width, radius = frames[i]
        mat = frame_matrix(pos, tan, width)
        sx, sz = (radius, 1.0) if reset_scale else (e.scale.x, e.scale.z)
        _apply(e, mat, (sx, sz))
        count += 1
    align_line(line, force=True)
    return count


def _handles(pts, i):
    """Maniglie destra/sinistra come le calcola il node group."""
    n = len(pts)
    p = pts[i].matrix_world.translation
    prev = pts[max(i - 1, 0)].matrix_world.translation
    nxt = pts[min(i + 1, n - 1)].matrix_world.translation
    d = (pts[i].matrix_world.to_3x3().col[2]).normalized()
    k = pts[i].scale.z * nodes.HANDLE_K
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
        sy = (a.scale.z + b.scale.z) / 2
    else:
        a = pts[i]
        step = (a.matrix_world.translation - pts[i - 1].matrix_world.translation).length if i > 0 else 1.0
        y_axis = a.matrix_world.to_3x3().col[2].normalized()
        pos = a.matrix_world.translation + y_axis * step * 0.5
        rot = a.matrix_world.to_quaternion()
        sx, sy = a.scale.x, a.scale.z
    e.matrix_world = Matrix.LocRotScale(pos, rot, Vector((sx, 1.0, sy)))
    if i == len(pts) - 1:
        # nuova estremita': eredita la direzione libera, il vecchio ultimo segue la curva
        set_free(e, True)
        set_free(a, False)
    pts.insert(i + 1, e)
    renumber(line, pts)
    align_line(line, force=True)
    return e


def remove_points(line, obs):
    pts = points(line)
    keep = [p for p in pts if p not in obs]
    if len(keep) < 2:
        return False
    for p in obs:
        bpy.data.objects.remove(p, do_unlink=True)
    renumber(line, keep)
    for e in (keep[0], keep[-1]):
        if not is_free(e):
            set_free(e, True)
    align_line(line, force=True)
    return True


def migrate_points_v2(line):
    """Linee create con la 1.0.0: la direzione era l'asse Y dell'empty, ora e' Z.
    Ruota ogni empty di -90° sul suo X (stessa forma del nastro) e imposta
    blocchi e direzione libera sulle estremita'."""
    rx = Matrix.Rotation(-1.5707963267948966, 4, "X")
    pts = points(line)
    for e in pts:
        q = (_rot(e).to_matrix().to_4x4() @ rx).to_quaternion()
        _set_rot(e, q)
        set_free(e, False)
    _mark_ends(pts)


def migrate_points_v3(line):
    """1.1.0 -> 1.2.0: le maniglie passano dalla scala Y alla scala Z dell'empty
    (cosi' S le scala direttamente) e gli empty diventano visibili in X-ray."""
    for e in points(line):
        e.scale.z = e.scale.y
        e.scale.y = 1.0
        e.lock_scale = (True, True, False)
        e.show_in_front = True


# ---------------------------------------------------------------- linee vincolate a una forma parametrica

def is_bound(line):
    src = line.sicim_linea.sorgente
    return bool(line.sicim_linea.vincolata and src is not None and src.type == "CURVE"
                and src.sicim_forma.attiva and src.data.splines)


def _lock_bound(e):
    """Punto vincolato: posizione dalla forma, si puo' solo torcere (R Z Z) e scalare."""
    e[FREE_KEY] = False
    e.rotation_mode = ROT_MODE
    e.lock_location = (True, True, True)
    e.lock_rotation = (True, True, False)
    e.empty_display_type = "ARROWS"


def _twist_of(e, frame):
    loc = frame.to_3x3().transposed() @ _rot(e).to_matrix()
    x = loc.col[0]
    return math.atan2(x.y, x.x)


def twists(line, mw=None):
    """Torsione di ogni empty rispetto al riferimento della curva sorgente (radianti)."""
    src = line.sicim_linea.sorgente
    frames = curve_frames(src, mw)
    out = []
    for e, (pos, tan, width, _r) in zip(points(line), frames):
        out.append(_twist_of(e, frame_matrix(pos, tan, width)))
    return out


def sync_bound(line, tw, reset_scale=False):
    """Mette gli empty sui punti della forma: posizione e direzione dalla curva,
    torsione conservata (tw, per indice). Aggiunge o toglie empty se il numero
    di punti della forma e' cambiato."""
    global _busy
    src = line.sicim_linea.sorgente
    frames = curve_frames(src)
    col = line_points_collection(line)
    old = points(line)
    result = []
    _busy = True
    try:
        for i, (pos, tan, width, radius) in enumerate(frames):
            t = tw[i] if i < len(tw) else (tw[-1] if tw else 0.0)
            mat = frame_matrix(pos, tan, width) @ Matrix.Rotation(t, 4, "Z")
            if i < len(old):
                e = old[i]
                sx, sz = (radius, 1.0) if reset_scale else (e.scale.x, e.scale.z)
            else:
                e = _new_point(line, col, f"__sl_new_{i:04d}")
                prev = result[-1] if result else None
                sx, sz = (prev.scale.x, prev.scale.z) if prev else (radius, 1.0)
            _lock_bound(e)
            _apply(e, mat, (sx, sz))
            result.append(e)
        for e in old[len(frames):]:
            bpy.data.objects.remove(e, do_unlink=True)
        if [e.name for e in result] != [point_name(line, i) for i in range(len(result))]:
            renumber(line, result)
        _bound_cache[line.name] = _matrix_key(src.matrix_world)
    finally:
        _busy = False
    line.update_tag()
    return result


def bind(line):
    """Vincola di nuovo la linea alla sua forma parametrica (torsioni conservate)."""
    line.sicim_linea.vincolata = True
    n = len(points(line))
    tw = twists(line) if n == len(curve_frames(line.sicim_linea.sorgente)) else []
    return sync_bound(line, tw)


def unbind(line):
    """Svincola la linea: gli empty tornano liberi di muoversi, la forma non li aggiorna piu'."""
    line.sicim_linea.vincolata = False
    pts = points(line)
    for e in pts:
        e.lock_location = (False, False, False)
        set_free(e, False)
    _mark_ends(pts)
    align_line(line, force=True)


_bound_cache = {}


def _matrix_key(m):
    return tuple(round(v, 6) for row in m for v in row)


# ---------------------------------------------------------------- allineamento automatico

_cache = {}
_busy = False


def _pos(e):
    # location e' sempre aggiornata; matrix_world lo e' solo dopo il depsgraph
    return e.matrix_world.translation.copy() if e.parent else e.location.copy()


def _rot(e):
    if e.rotation_mode == "QUATERNION":
        return e.rotation_quaternion.normalized()
    if e.rotation_mode == "AXIS_ANGLE":
        a = e.rotation_axis_angle
        return Quaternion(Vector(a[1:]), a[0])
    return e.rotation_euler.to_quaternion()


def _set_rot(e, q):
    if e.rotation_mode != ROT_MODE:
        e.rotation_mode = ROT_MODE
    e.rotation_euler = q.to_euler(ROT_MODE, e.rotation_euler)


def auto_tangent(pts, i):
    """Tangente che la curva avrebbe nel punto: dal precedente al successivo."""
    n = len(pts)
    prev = _pos(pts[max(i - 1, 0)])
    nxt = _pos(pts[min(i + 1, n - 1)])
    d = nxt - prev
    return d.normalized() if d.length > 1e-9 else None


def align_line(line, force=False):
    """Ruota ogni punto non libero del minimo necessario perche' il suo asse Z
    segua la curva: la torsione (rotazione attorno a Z) resta quella che hai dato.
    Le estremita' diventano sempre a direzione libera."""
    global _busy
    if is_bound(line):
        return  # la direzione la decide la forma (sync_bound)
    pts = points(line)
    key = tuple(tuple(round(c, 5) for c in _pos(p)) for p in pts)
    if not force and _cache.get(line.name) == key:
        return
    _cache[line.name] = key
    _busy = True
    try:
        if pts:
            for e in (pts[0], pts[-1]):
                if not is_free(e):
                    set_free(e, True)
        for i, e in enumerate(pts):
            if is_free(e):
                continue
            d = auto_tangent(pts, i)
            if d is None:
                continue
            if e.parent:
                continue  # punti imparentati: non li tocchiamo
            q = _rot(e)
            z = q @ Vector((0.0, 0.0, 1.0))
            if z.angle(d, 0.0) < 1e-4:
                continue
            _set_rot(e, z.rotation_difference(d) @ q)
    finally:
        _busy = False


@persistent
def on_depsgraph_update(scene, depsgraph):
    if _busy:
        return
    props = getattr(scene, "sicim_linea", None)
    if props is not None and not getattr(props, "allinea", True):
        return
    for line in all_lines(scene):
        if is_bound(line):
            # la curva della forma e' stata spostata/ruotata: i punti la seguono
            src = line.sicim_linea.sorgente
            key = _matrix_key(src.matrix_world)
            old = _bound_cache.get(line.name)
            if old is not None and old != key:
                tw = twists(line, Matrix([old[i:i + 4] for i in range(0, 16, 4)]))
                sync_bound(line, tw)
            _bound_cache[line.name] = key
        else:
            align_line(line)


@persistent
def on_load(_dummy):
    _cache.clear()
    _bound_cache.clear()
    _update_end_display()


# ---------------------------------------------------------------- empty agli estremi

END_KEY = "sicim_estremo"   # proprieta' ID sull'empty: "Inizio" o "Fine"
# sfera: non si confondono con i punti della linea (a tre assi / freccia)
END_DISPLAY = "SPHERE"
END_SIZE = 0.15


def _update_end_display():
    for o in bpy.data.objects:
        if o.type == "EMPTY" and o.get(END_KEY) in nodes.END_VERTS and o.empty_display_type == "ARROWS":
            o.empty_display_type = END_DISPLAY


def end_empties(line):
    """{'Inizio': empty, 'Fine': empty} (solo quelli esistenti)."""
    return {o[END_KEY]: o for o in line.children if o.type == "EMPTY" and o.get(END_KEY) in nodes.END_VERTS}


def ensure_end_empties(line):
    """Crea (o ricollega) gli empty all'inizio e alla fine del tratto visibile del nastro.
    Sono imparentati ai vertici "estremi" del node group (Vertex 3): seguono posizione
    e orientamento del nastro mentre scorre (X = larghezza, Y = faccia, Z = direzione di marcia).
    Non stanno nella collezione dei punti, quindi non cambiano la forma della linea."""
    have = end_empties(line)
    cols = line.users_collection or (bpy.context.scene.collection,)
    out = {}
    for lab, verts in nodes.END_VERTS.items():
        e = have.get(lab)
        if e is None:
            e = bpy.data.objects.new(f"{line.name}_{lab}", None)
            e.empty_display_type = END_DISPLAY
            e.empty_display_size = END_SIZE
            e.show_in_front = True
            e[END_KEY] = lab
            for c in cols:
                c.objects.link(e)
            e.parent = line
            e.location = (0.0, 0.0, 0.0)
            e.rotation_euler = (0.0, 0.0, 0.0)
        if e.empty_display_type == "ARROWS":  # 1.5.0 li creava a tre assi
            e.empty_display_type = END_DISPLAY
        e.parent_type = "VERTEX_3"
        e.parent_vertices = verts
        # indici della mesh finale (generata dai nodi), non di quella originale (vuota)
        e.use_parent_final_indices = True
        e.matrix_parent_inverse = Matrix.Identity(4)
        out[lab] = e
    return out


# ---------------------------------------------------------------- linee

def create_line(context, curve_ob, name="SICIM_Linea", vincola=None):
    """vincola: None = vincolata se la curva e' una forma parametrica."""
    scene = context.scene
    root = _root_collection(scene)
    me = bpy.data.meshes.new(name)
    line = bpy.data.objects.new(name, me)
    root.objects.link(line)
    line.sicim_linea.is_linea = True
    line.sicim_linea.sorgente = curve_ob
    line.sicim_linea.vincolata = curve_ob.sicim_forma.attiva if vincola is None else vincola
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
    ensure_end_empties(line)
    return line


def duplicate_settings(src, dst):
    nodes.restore(line_group(dst), {k: v for k, v in nodes.snapshot(line_group(src)).items() if k != "punti"})


def delete_line(line):
    col = line_points_collection(line)
    ng = line_group(line)
    for e in end_empties(line).values():
        bpy.data.objects.remove(e, do_unlink=True)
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
