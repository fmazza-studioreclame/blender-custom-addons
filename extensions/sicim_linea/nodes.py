# SPDX-License-Identifier: GPL-3.0-or-later
"""Costruzione del node group Geometry Nodes della linea SICIM.

Ogni linea ha il suo node group (copia indipendente), cosi' parametri e
curva di velocita' restano separati tra le linee. I parametri vivono dentro
il gruppo in nodi chiamati ``PAR_<chiave>``: il pannello li legge e scrive
direttamente, e "Aggiorna nodi" li conserva quando ricostruisce il gruppo.
"""

import bpy

GROUP_PREFIX = "SICIM_Linea3D_"
NODES_VERSION = 1

# chiave -> (tipo, default)
PARAMS = {
    "mid": ("VALUE", 12.0),
    "outer": ("VALUE", 36.0),
    "spessore": ("VALUE", 1.6),
    "liscia": ("INT", 20),
    "modo": ("INT", 0),
    "inizio": ("VALUE", 1.0),
    "durata": ("VALUE", 96.0),
    "scia": ("VALUE", 0.3),
    "start": ("VALUE", 0.0),
    "end": ("VALUE", 1.0),
}

# Attributi interni
A_UP = "sl_up"
A_TENSION = "sl_tension"
A_NRM = "sl_nrm"

# Fattore maniglie: con tensione 1 la curva e' morbida (vicina a un arco)
HANDLE_K = 0.39


class _B:
    def __init__(self, ng):
        self.ng = ng
        self.N = ng.nodes
        self.L = ng.links

    def n(self, idname, x, y, name=None, label=None, **props):
        nd = self.N.new(idname)
        nd.location = (x, y)
        if name:
            nd.name = name
        if label:
            nd.label = label
        for k, v in props.items():
            setattr(nd, k, v)
        return nd

    def ln(self, a, b):
        self.L.new(a, b)

    def math(self, op, a, b, x, y, clamp=False, label=None):
        nd = self.n("ShaderNodeMath", x, y, label=label, operation=op, use_clamp=clamp)
        self._in(nd.inputs[0], a)
        self._in(nd.inputs[1], b)
        return nd.outputs[0]

    def vmath(self, op, a, b, x, y, label=None):
        nd = self.n("ShaderNodeVectorMath", x, y, label=label, operation=op)
        self._in(nd.inputs[0], a)
        if b is not None:
            if op == "SCALE":
                self._in(nd.inputs["Scale"], b)
            else:
                self._in(nd.inputs[1], b)
        out = nd.outputs["Value"] if op in ("LENGTH", "DOT_PRODUCT", "DISTANCE") else nd.outputs["Vector"]
        return out

    def _in(self, sock, v):
        if v is None:
            return
        if isinstance(v, bpy.types.NodeSocket):
            self.ln(v, sock)
        else:
            sock.default_value = v

    def store(self, geo, dtype, domain, name, value, x, y):
        nd = self.n("GeometryNodeStoreNamedAttribute", x, y, data_type=dtype, domain=domain)
        nd.inputs["Name"].default_value = name
        self.ln(geo, nd.inputs["Geometry"])
        self._in(nd.inputs["Value"], value)
        return nd.outputs["Geometry"]

    def attr(self, dtype, name, x, y):
        nd = self.n("GeometryNodeInputNamedAttribute", x, y, data_type=dtype)
        nd.inputs["Name"].default_value = name
        return nd.outputs["Attribute"]


def _ensure_interface(ng):
    names = {(i.in_out, i.name) for i in ng.interface.items_tree if getattr(i, "item_type", "") == "SOCKET"}
    if ("INPUT", "Geometry") not in names:
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    if ("OUTPUT", "Geometry") not in names:
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")


def _resample_length(b, geo, length, x, y, label=None):
    nd = b.n("GeometryNodeResampleCurve", x, y, label=label)
    nd.inputs["Mode"].default_value = "Length"
    nd.inputs["Length"].default_value = length
    b.ln(geo, nd.inputs["Curve"])
    return nd.outputs["Curve"]


def build(ng, collection=None, mat_esterno=None, mat_interno=None):
    """Svuota e ricostruisce la logica del gruppo. Non conserva i valori:
    per quello usare ``snapshot`` / ``restore``."""
    ng.nodes.clear()
    _ensure_interface(ng)
    ng["sicim_nodes_version"] = NODES_VERSION
    b = _B(ng)

    gout = b.n("NodeGroupOutput", 4200, 0)
    b.n("NodeGroupInput", -2600, 400)

    # ---------- parametri ----------
    P = {}
    y = 0
    for key, (kind, default) in PARAMS.items():
        if kind == "VALUE":
            nd = b.n("ShaderNodeValue", -2600, y, name="PAR_" + key, label=key)
            nd.outputs[0].default_value = default
            P[key] = nd.outputs[0]
        else:
            nd = b.n("FunctionNodeInputInt", -2600, y, name="PAR_" + key, label=key, integer=default)
            P[key] = nd.outputs[0]
        y -= 90

    # ---------- punti (empty) -> curva ----------
    ci = b.n("GeometryNodeCollectionInfo", -2300, 800, name="PAR_punti", label="Punti", transform_space="RELATIVE")
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = False
    if collection is not None:
        ci.inputs["Collection"].default_value = collection

    rot = b.n("GeometryNodeInputInstanceRotation", -2300, 600)
    rv = b.n("FunctionNodeRotateVector", -2100, 600)
    rv.inputs["Vector"].default_value = (0.0, 0.0, 1.0)
    b.ln(rot.outputs["Rotation"], rv.inputs["Rotation"])
    sc = b.n("GeometryNodeInputInstanceScale", -2300, 450)
    sep = b.n("ShaderNodeSeparateXYZ", -2100, 450)
    b.ln(sc.outputs["Scale"], sep.inputs[0])

    g = b.store(ci.outputs["Instances"], "FLOAT_VECTOR", "INSTANCE", A_UP, rv.outputs[0], -1900, 800)
    g = b.store(g, "FLOAT", "INSTANCE", A_TENSION, sep.outputs["Y"], -1700, 800)
    itp = b.n("GeometryNodeInstancesToPoints", -1500, 800)
    b.ln(g, itp.inputs["Instances"])
    b.ln(sep.outputs["X"], itp.inputs["Radius"])
    ptc = b.n("GeometryNodePointsToCurves", -1300, 800)
    b.ln(itp.outputs["Points"], ptc.inputs["Points"])
    spt = b.n("GeometryNodeCurveSplineType", -1100, 800, spline_type="BEZIER")
    b.ln(ptc.outputs["Curves"], spt.inputs["Curve"])
    sht = b.n("GeometryNodeCurveSetHandles", -900, 800, handle_type="FREE")
    b.ln(spt.outputs["Curve"], sht.inputs["Curve"])

    # maniglie calcolate dalla tensione (scala Y dell'empty)
    idx = b.n("GeometryNodeInputIndex", -1300, 300).outputs[0]
    pos = b.n("GeometryNodeInputPosition", -1300, 200).outputs[0]
    dsz = b.n("GeometryNodeAttributeDomainSize", -1300, 100, component="CURVE")
    b.ln(ptc.outputs["Curves"], dsz.inputs["Geometry"])
    last = b.math("SUBTRACT", dsz.outputs["Point Count"], 1.0, -1100, 100)
    i_prev = b.math("MAXIMUM", b.math("SUBTRACT", idx, 1.0, -1100, 300), 0.0, -900, 300)
    i_next = b.math("MINIMUM", b.math("ADD", idx, 1.0, -1100, 200), last, -900, 200)
    fp = b.n("GeometryNodeFieldAtIndex", -700, 300, data_type="FLOAT_VECTOR", domain="POINT")
    b.ln(pos, fp.inputs["Value"]); b.ln(i_prev, fp.inputs["Index"])
    fn = b.n("GeometryNodeFieldAtIndex", -700, 150, data_type="FLOAT_VECTOR", domain="POINT")
    b.ln(pos, fn.inputs["Value"]); b.ln(i_next, fn.inputs["Index"])
    prev, nxt = fp.outputs[0], fn.outputs[0]
    direc = b.vmath("NORMALIZE", b.vmath("SUBTRACT", nxt, prev, -500, 400), None, -300, 400)
    tens = b.attr("FLOAT", A_TENSION, -700, 0)
    kt = b.math("MULTIPLY", tens, HANDLE_K, -500, 0)
    d_next = b.vmath("DISTANCE", nxt, pos, -500, 250)
    d_prev = b.vmath("DISTANCE", pos, prev, -500, 100)
    r_len = b.math("MULTIPLY", d_next, kt, -300, 250)
    l_len = b.math("MULTIPLY", d_prev, kt, -300, 100)
    right = b.vmath("ADD", pos, b.vmath("SCALE", direc, r_len, -100, 300), 100, 300)
    left = b.vmath("SUBTRACT", pos, b.vmath("SCALE", direc, l_len, -100, 150), 100, 150)
    shl = b.n("GeometryNodeSetCurveHandlePositions", -700, 800, mode="LEFT")
    b.ln(sht.outputs["Curve"], shl.inputs["Curve"]); b.ln(left, shl.inputs["Position"])
    shr = b.n("GeometryNodeSetCurveHandlePositions", -500, 800, mode="RIGHT")
    b.ln(shl.outputs["Curve"], shr.inputs["Curve"]); b.ln(right, shr.inputs["Position"])

    # ---------- orientamento: larghezza = Tangente x Up, poi blur ----------
    base = _resample_length(b, shr.outputs["Curve"], 0.02, -300, 800, label="Campionamento base")
    tan = b.n("GeometryNodeInputTangent", -300, 600).outputs[0]
    upv = b.attr("FLOAT_VECTOR", A_UP, -300, 500)
    w = b.vmath("NORMALIZE", b.vmath("CROSS_PRODUCT", tan, upv, -100, 600), None, 100, 600)
    blur = b.n("GeometryNodeBlurAttribute", 300, 600, data_type="FLOAT_VECTOR", label="Liscia orientamento")
    b.ln(w, blur.inputs["Value"]); b.ln(P["liscia"], blur.inputs["Iterations"])
    g = b.store(base, "FLOAT_VECTOR", "POINT", A_NRM, blur.outputs[0], 500, 800)

    # ---------- tempo -> Start / End ----------
    st = b.n("GeometryNodeInputSceneTime", -900, -900)
    dur = b.math("MAXIMUM", P["durata"], 1.0, -700, -1000)
    t = b.math("DIVIDE", b.math("SUBTRACT", st.outputs["Frame"], P["inizio"], -700, -900), dur, -500, -900, clamp=True)
    fc = b.n("ShaderNodeFloatCurve", -300, -900, name="PAR_velocita", label="Velocita'")
    fc.inputs["Factor"].default_value = 1.0
    b.ln(t, fc.inputs["Value"])
    p = b.math("ADD", fc.outputs[0], 0.0, 0, -900, clamp=True, label="Progresso")
    # modo 1: scia
    e1 = b.math("MULTIPLY", p, b.math("ADD", P["scia"], 1.0, 0, -1100), 200, -1100)
    s1 = b.math("SUBTRACT", e1, P["scia"], 400, -1100)
    # modo 2: disegna e cancella
    p2 = b.math("MULTIPLY", p, 2.0, 200, -1300)
    e2 = b.math("MINIMUM", p2, 1.0, 400, -1300)
    s2 = b.math("MAXIMUM", b.math("SUBTRACT", p2, 1.0, 400, -1400), 0.0, 600, -1400)

    def iswitch(vals, x, y, label):
        nd = b.n("GeometryNodeIndexSwitch", x, y, data_type="FLOAT", label=label)
        while len(nd.index_switch_items) < len(vals):
            nd.index_switch_items.new()
        b.ln(P["modo"], nd.inputs["Index"])
        for i, v in enumerate(vals):
            b._in(nd.inputs[i + 1], v)
        return nd.outputs[0]

    S = b.math("ADD", iswitch([0.0, s1, s2, P["start"]], 800, -900, "Start per modo"), 0.0, 1000, -900, clamp=True, label="Start")
    E = b.math("ADD", iswitch([p, e1, e2, P["end"]], 800, -1150, "End per modo"), 0.0, 1000, -1150, clamp=True, label="End")
    visible = b.n("FunctionNodeCompare", 1200, -1000, data_type="FLOAT", operation="GREATER_THAN")
    b.ln(b.math("SUBTRACT", E, S, 1200, -1150), visible.inputs[0])
    visible.inputs[1].default_value = 0.0005

    trim = b.n("GeometryNodeTrimCurve", 1200, 800, mode="FACTOR")
    b.ln(g, trim.inputs[0]); b.ln(S, trim.inputs[2]); b.ln(E, trim.inputs[3])
    rs = _resample_length(b, trim.outputs["Curve"], 0.05, 1400, 800)
    scn = b.n("GeometryNodeSetCurveNormal", 1600, 800)
    scn.inputs["Mode"].default_value = "Free"
    b.ln(rs, scn.inputs["Curve"])
    b.ln(b.vmath("NORMALIZE", b.attr("FLOAT_VECTOR", A_NRM, 1400, 600), None, 1600, 600), scn.inputs["Normal"])
    curve = scn.outputs["Curve"]

    # ---------- profilo a tre fasce ----------
    mid = b.math("DIVIDE", P["mid"], 100.0, -900, -300)
    out = b.math("DIVIDE", P["outer"], 100.0, -900, -400)
    nmid = b.math("MULTIPLY", mid, -1.0, -700, -300)
    nout = b.math("MULTIPLY", out, -1.0, -700, -400)

    def xvec(v, x, y):
        nd = b.n("ShaderNodeCombineXYZ", x, y)
        b.ln(v, nd.inputs[0])
        return nd.outputs[0]

    v_mid, v_out = xvec(mid, -500, -300), xvec(out, -500, -400)
    v_nmid, v_nout = xvec(nmid, -500, -500), xvec(nout, -500, -600)

    def line(a, c, x, y):
        nd = b.n("GeometryNodeCurvePrimitiveLine", x, y)
        b.ln(a, nd.inputs["Start"]); b.ln(c, nd.inputs["End"])
        return nd.outputs[0]

    radius = b.n("GeometryNodeInputRadius", 1600, 400).outputs[0]

    def c2m(prof, x, y):
        nd = b.n("GeometryNodeCurveToMesh", x, y)
        b.ln(curve, nd.inputs["Curve"]); b.ln(prof, nd.inputs["Profile Curve"]); b.ln(radius, nd.inputs["Scale"])
        return nd.outputs[0]

    m_a = c2m(line(v_mid, v_out, 1600, 200), 1900, 300)
    m_b = c2m(line(v_nout, v_nmid, 1600, 100), 1900, 150)
    m_c = c2m(line(v_nmid, v_mid, 1600, 0), 1900, 0)

    s20 = b.math("DIVIDE", P["spessore"], 20.0, 1900, -200)
    s40 = b.math("DIVIDE", P["spessore"], 40.0, 1900, -300)
    s80 = b.math("DIVIDE", P["spessore"], 80.0, 1900, -400)

    def join(socks, x, y):
        nd = b.n("GeometryNodeJoinGeometry", x, y)
        for s in reversed(socks):
            b.ln(s, nd.inputs[0])
        return nd.outputs[0]

    def extrude(m, scale, x, y):
        nd = b.n("GeometryNodeExtrudeMesh", x, y, mode="FACES")
        b.ln(m, nd.inputs["Mesh"]); b.ln(scale, nd.inputs["Offset Scale"])
        return nd.outputs["Mesh"]

    def set_mat(m, name, mat, x, y):
        nd = b.n("GeometryNodeSetMaterial", x, y, name=name)
        b.ln(m, nd.inputs["Geometry"])
        if mat is not None:
            nd.inputs["Material"].default_value = mat
        return nd.outputs[0]

    lat = join([m_a, m_b], 2100, 250)
    lat = join([extrude(lat, s20, 2300, 300), lat], 2500, 250)
    lat = set_mat(lat, "PAR_mat_esterno", mat_esterno, 2700, 250)

    spos = b.n("GeometryNodeSetPosition", 2100, 0)
    b.ln(m_c, spos.inputs["Geometry"])
    b.ln(b.vmath("SCALE", b.n("GeometryNodeInputNormal", 1900, -500).outputs[0], s80, 2100, -200), spos.inputs["Offset"])
    cen = join([extrude(spos.outputs[0], s40, 2300, 0), spos.outputs[0]], 2500, 0)
    cen = set_mat(cen, "PAR_mat_interno", mat_interno, 2700, 0)

    allm = join([lat, cen], 2900, 150)
    sm = b.n("GeometryNodeSetShadeSmooth", 3100, 150, domain="FACE")
    b.ln(allm, sm.inputs["Mesh"])
    sharp = b.n("GeometryNodeSetShadeSmooth", 3300, 150, domain="EDGE")
    b.ln(sm.outputs[0], sharp.inputs["Mesh"])
    sharp.inputs["Shade Smooth"].default_value = False
    ea = b.n("GeometryNodeInputMeshEdgeAngle", 3100, -50)
    cmp = b.n("FunctionNodeCompare", 3300, -50, data_type="FLOAT", operation="GREATER_THAN")
    b.ln(ea.outputs["Unsigned Angle"], cmp.inputs[0])
    cmp.inputs[1].default_value = 0.524
    b.ln(cmp.outputs[0], sharp.inputs["Selection"])

    sw = b.n("GeometryNodeSwitch", 3800, 0, input_type="GEOMETRY")
    b.ln(visible.outputs[0], sw.inputs["Switch"])
    b.ln(sharp.outputs[0], sw.inputs["True"])
    b.ln(sw.outputs[0], gout.inputs[0])
    return ng


# ---------- lettura / scrittura parametri ----------

def param_node(ng, key):
    return ng.nodes.get("PAR_" + key) if ng else None


def get_param(ng, key):
    nd = param_node(ng, key)
    if nd is None:
        return PARAMS[key][1]
    if PARAMS[key][0] == "INT":
        return nd.integer
    return nd.outputs[0].default_value


def set_param(ng, key, value):
    nd = param_node(ng, key)
    if nd is None:
        return
    if PARAMS[key][0] == "INT":
        nd.integer = int(value)
    else:
        nd.outputs[0].default_value = value


def curve_node(ng):
    return ng.nodes.get("PAR_velocita") if ng else None


def snapshot(ng):
    """Valori dei parametri, curva di velocita', collezione e materiali."""
    snap = {"params": {k: get_param(ng, k) for k in PARAMS if param_node(ng, k)}}
    fc = curve_node(ng)
    if fc:
        c = fc.mapping.curves[0]
        snap["curve"] = [(tuple(p.location), p.handle_type) for p in c.points]
    for key, sock in (("punti", "Collection"), ("mat_esterno", "Material"), ("mat_interno", "Material")):
        nd = ng.nodes.get("PAR_" + key)
        if nd:
            snap[key] = nd.inputs[sock].default_value
    return snap


def set_curve_points(fc, pts):
    c = fc.mapping.curves[0]
    while len(c.points) > 2:
        c.points.remove(c.points[-1])
    while len(c.points) < len(pts):
        c.points.new(0.5, 0.5)
    # assegnazione ordinata (i punti vengono riordinati per X da Blender)
    for p, (loc, ht) in zip(c.points, sorted(pts, key=lambda it: it[0][0])):
        p.location = loc
        p.handle_type = ht
    fc.mapping.update()


def restore(ng, snap):
    for k, v in snap.get("params", {}).items():
        set_param(ng, k, v)
    fc = curve_node(ng)
    if fc and snap.get("curve"):
        set_curve_points(fc, snap["curve"])
    for key, sock in (("punti", "Collection"), ("mat_esterno", "Material"), ("mat_interno", "Material")):
        nd = ng.nodes.get("PAR_" + key)
        if nd and snap.get(key) is not None:
            nd.inputs[sock].default_value = snap[key]


def rebuild_keep(ng):
    snap = snapshot(ng)
    build(ng)
    restore(ng, snap)
