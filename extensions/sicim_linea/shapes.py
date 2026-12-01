# SPDX-License-Identifier: GPL-3.0-or-later
"""Curve parametriche: spirale, sinusoide, ellisse.

I parametri restano salvati sull'oggetto curva (ob.sicim_forma): cambiandoli la
curva si ricostruisce e le linee vincolate la seguono. Gli empty di una linea
vincolata hanno la posizione bloccata e conservano solo la loro torsione.
"""

import math

import bpy
from mathutils import Matrix, Vector


def spiral_points(r0, r1, p0, p1, turns, per_turn, clockwise, profile=1.0,
                  tail_len=0.0, tail_bend=0.0):
    """Raggio e passo (altezza per giro) variano dall'inizio alla fine.
    profile: 1 = raggio lineare (cono dritto); >1 il raggio cala in fretta alla base
    e piano verso la cima (sagoma morbida); <1 il contrario.
    tail_len / tail_bend: coda d'ingresso prima del primo giro, lunga tail_len,
    tangente alla spirale e curvata di tail_bend gradi sul piano orizzontale."""
    n = max(2, int(round(turns * per_turn)) + 1)
    sign = -1.0 if clockwise else 1.0
    k = max(profile, 0.01)
    spiral_points.tail = 0

    def pos(u):
        t = u * turns             # giri percorsi
        r = r1 + (r0 - r1) * (1.0 - u) ** k
        # z = integrale del passo, che varia linearmente con i giri
        z = p0 * t + (p1 - p0) * t * t / (2.0 * turns) if turns > 0 else 0.0
        a = sign * 2.0 * math.pi * t
        return Vector((r * math.cos(a), r * math.sin(a), z))

    pts = [pos(i / (n - 1)) for i in range(n)]
    if tail_len > 1e-6:
        d = pos(1e-4) - pts[0]
        d.z = 0.0
        d = -d.normalized() if d.length > 1e-9 else Vector((1.0, 0.0, 0.0))
        step = max((pts[1] - pts[0]).length, 1e-3)
        m = max(1, int(round(tail_len / step)))
        bend = math.radians(tail_bend)
        tail, p = [], pts[0].copy()
        for j in range(m):
            # la direzione ruota un po' a ogni passo: la coda diventa un arco
            d = Matrix.Rotation(-sign * bend / m, 3, "Z") @ d
            p = p + d * (tail_len / m)
            tail.append(p.copy())
        pts = list(reversed(tail)) + pts
    spiral_points.tail = len(pts) - n   # punti di coda, per conservare le torsioni
    return pts


def sine_points(length, a0, a1, cycles, phase_deg, per_cycle, vertical):
    n = max(2, int(round(cycles * per_cycle)) + 1)
    ph = math.radians(phase_deg)
    pts = []
    for i in range(n):
        u = i / (n - 1)
        amp = a0 + (a1 - a0) * u
        v = amp * math.sin(2.0 * math.pi * cycles * u + ph)
        x = length * u
        pts.append(Vector((x, 0.0, v)) if vertical else Vector((x, v, 0.0)))
    return pts


def ellipse_points(rx, ry, start_deg, end_deg, count):
    n = max(2, count)
    a0, a1 = math.radians(start_deg), math.radians(end_deg)
    return [Vector((rx * math.cos(a0 + (a1 - a0) * i / (n - 1)),
                    ry * math.sin(a0 + (a1 - a0) * i / (n - 1)), 0.0)) for i in range(n)]


NAMES = {"SPIRALE": "SICIM_Spirale", "SINUSOIDE": "SICIM_Sinusoide", "ELLISSE": "SICIM_Ellisse"}


def points_from(f):
    """Punti della forma descritta dalle proprieta' f (ob.sicim_forma)."""
    spiral_points.tail = 0
    if f.tipo == "SPIRALE":
        return spiral_points(f.raggio_iniziale, f.raggio_finale, f.passo_iniziale,
                             f.passo_finale, f.giri, f.punti_giro, f.orario,
                             f.profilo, f.coda_lunghezza, f.coda_curva)
    if f.tipo == "SINUSOIDE":
        return sine_points(f.lunghezza, f.ampiezza_iniziale, f.ampiezza_finale,
                           f.frequenza, f.fase, f.punti_onda, f.verticale)
    return ellipse_points(f.raggio_x, f.raggio_y, f.angolo_inizio, f.angolo_fine, f.punti_ellisse)


def is_parametric(ob):
    return ob is not None and ob.type == "CURVE" and ob.sicim_forma.attiva


def _fill(cd, pts, tilt_deg):
    cd.splines.clear()
    sp = cd.splines.new("BEZIER")
    sp.bezier_points.add(len(pts) - 1)
    tilt = math.radians(tilt_deg)
    for bp, co in zip(sp.bezier_points, pts):
        bp.co = co
        bp.handle_left_type = bp.handle_right_type = "AUTO"
        bp.tilt = tilt


def make_curve(context, name, location):
    """Curva vuota pronta per essere riempita da rebuild()."""
    cd = bpy.data.curves.new(name, "CURVE")
    cd.dimensions = "3D"
    cd.twist_mode = "MINIMUM"
    ob = bpy.data.objects.new(name, cd)
    ob.location = location
    (context.collection or context.scene.collection).objects.link(ob)
    ob.sicim_forma.attiva = True
    return ob


def rebuild(ob):
    """Ricostruisce la curva dai parametri e aggiorna le linee vincolate."""
    from . import core  # import ritardato: core usa questo modulo
    f = ob.sicim_forma
    lines = [l for l in bpy.data.objects if core.is_line(l) and l.sicim_linea.sorgente == ob and l.sicim_linea.vincolata]
    # torsione di ogni empty rispetto alla curva attuale, prima di cambiarla
    twists = {l.name: core.twists(l) for l in lines}
    pts = points_from(f)
    # se cambia il numero di punti di coda, sposta le torsioni per restare sugli stessi giri
    shift = spiral_points.tail - ob.get("sicim_coda_n", 0)
    ob["sicim_coda_n"] = spiral_points.tail
    for k, tw in twists.items():
        if shift > 0 and tw:
            twists[k] = [tw[0]] * shift + tw
        elif shift < 0:
            twists[k] = tw[-shift:]
    _fill(ob.data, pts, f.tilt)
    ob.data.update_tag()
    for l in lines:
        core.sync_bound(l, twists[l.name])
