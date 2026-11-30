# SPDX-License-Identifier: GPL-3.0-or-later
"""Curve parametriche di partenza: spirale, sinusoide, ellisse.

Generano una normale curva Bezier (maniglie automatiche) che si puo'
modificare a mano e poi usare con "Nuova linea dalla curva".
"""

import math

import bpy
from mathutils import Matrix, Vector


def spiral_points(r0, r1, p0, p1, turns, per_turn, clockwise):
    """Raggio e passo (altezza per giro) variano linearmente dall'inizio alla fine."""
    n = max(2, int(round(turns * per_turn)) + 1)
    sign = -1.0 if clockwise else 1.0
    pts = []
    for i in range(n):
        u = i / (n - 1)           # 0..1 lungo la spirale
        t = u * turns             # giri percorsi
        r = r0 + (r1 - r0) * u
        # z = integrale del passo, che varia linearmente con i giri
        z = p0 * t + (p1 - p0) * t * t / (2.0 * turns) if turns > 0 else 0.0
        a = sign * 2.0 * math.pi * t
        pts.append(Vector((r * math.cos(a), r * math.sin(a), z)))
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


def make_curve(context, name, pts, tilt_deg, location):
    cd = bpy.data.curves.new(name, "CURVE")
    cd.dimensions = "3D"
    cd.twist_mode = "MINIMUM"
    sp = cd.splines.new("BEZIER")
    sp.bezier_points.add(len(pts) - 1)
    for bp, co in zip(sp.bezier_points, pts):
        bp.co = co
        bp.handle_left_type = bp.handle_right_type = "AUTO"
        bp.tilt = math.radians(tilt_deg)
    ob = bpy.data.objects.new(name, cd)
    ob.location = location
    (context.collection or context.scene.collection).objects.link(ob)
    return ob
