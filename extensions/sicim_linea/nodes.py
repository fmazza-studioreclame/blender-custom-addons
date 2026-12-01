# SPDX-License-Identifier: GPL-3.0-or-later
"""Costruzione del node group Geometry Nodes della linea SICIM.

Ogni linea ha il suo node group (copia indipendente), cosi' parametri e
curva di velocita' restano separati tra le linee. I parametri vivono dentro
il gruppo in nodi chiamati ``PAR_<chiave>``: il pannello li legge e scrive
direttamente, e "Aggiorna nodi" li conserva quando ricostruisce il gruppo.
"""

import bpy

GROUP_PREFIX = "SICIM_Linea3D_"
NODES_VERSION = 4

# chiave -> (tipo, default)
PARAMS = {
    "mid": ("VALUE", 12.0),
    "outer": ("VALUE", 36.0),
    "spessore": ("VALUE", 1.6),
    "liscia": ("INT", 20),
    "centrale": ("BOOL", True),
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
A_DIR = "sl_dir"

# Vertici "estremi": 3 per l'inizio (indici 0-2) e 3 per la fine (3-5) del tratto
# visibile, sempre in testa alla mesh. Gli empty <linea>_Inizio / _Fine sono
# imparentati a questi vertici (parent Vertex 3) e seguono il nastro.
END_VERTS = {"Inizio": (0, 1, 2), "Fine": (3, 4, 5)}
END_SIZE = 0.01

# Fattore maniglie: con tensione 1 la curva e' morbida (vicina a un arco)
HANDLE_K = 0.39



class _B:
    """Piccolo helper per creare nodi dentro frame ("sezioni").
    Le coordinate passate a ``n`` sono locali alla sezione corrente."""

    def __init__(self, ng):
        self.ng = ng
        self.N = ng.nodes
        self.L = ng.links
        self.frame = None
        self.ox = self.oy = 0.0

    def section(self, label, ox, oy, color=None):
        fr = self.N.new("NodeFrame")
        fr.label = label
        fr.label_size = 20
        fr.shrink = True
        if color:
            fr.use_custom_color = True
            fr.color = color
        self.frame = fr
        self.ox, self.oy = ox, oy
        return fr

    def n(self, idname, x, y, name=None, label=None, **props):
        nd = self.N.new(idname)
        if name:
            nd.name = name
        if label:
            nd.label = label
        for k, v in props.items():
            setattr(nd, k, v)
        if self.frame is not None:
            nd.parent = self.frame
        nd.location = (self.ox + x, self.oy + y)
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
        return nd.outputs["Value"] if op in ("LENGTH", "DOT_PRODUCT", "DISTANCE") else nd.outputs["Vector"]

    def _in(self, sock, v):
        if v is None:
            return
        if isinstance(v, bpy.types.NodeSocket):
            self.ln(v, sock)
        else:
            sock.default_value = v

    def store(self, geo, dtype, domain, name, value, x, y, label=None):
        nd = self.n("GeometryNodeStoreNamedAttribute", x, y, label=label, data_type=dtype, domain=domain)
        nd.inputs["Name"].default_value = name
        self.ln(geo, nd.inputs["Geometry"])
        self._in(nd.inputs["Value"], value)
        return nd.outputs["Geometry"]

    def attr(self, dtype, name, x, y, label=None):
        nd = self.n("GeometryNodeInputNamedAttribute", x, y, label=label, data_type=dtype)
        nd.inputs["Name"].default_value = name
        return nd.outputs["Attribute"]

    def resample_length(self, geo, length, x, y, label=None):
        nd = self.n("GeometryNodeResampleCurve", x, y, label=label)
        nd.inputs["Mode"].default_value = "Length"
        nd.inputs["Length"].default_value = length
        self.ln(geo, nd.inputs["Curve"])
        return nd.outputs["Curve"]

    def reroute(self, sock, x, y, label=None):
        nd = self.n("NodeReroute", x, y, label=label)
        self.ln(sock, nd.inputs[0])
        return nd.outputs[0]


def _ensure_interface(ng):
    names = {(i.in_out, i.name) for i in ng.interface.items_tree if getattr(i, "item_type", "") == "SOCKET"}
    if ("INPUT", "Geometry") not in names:
        ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    if ("OUTPUT", "Geometry") not in names:
        ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")


# Colori dei frame (RGB, toni scuri leggibili nel node editor)
C_PARAM = (0.30, 0.22, 0.10)
C_INPUT = (0.12, 0.22, 0.32)
C_CALC = (0.16, 0.16, 0.24)
C_TIME = (0.26, 0.14, 0.20)
C_MESH = (0.12, 0.26, 0.16)
C_OUT = (0.22, 0.22, 0.22)

PARAM_LABELS = {
    "mid": "Fascia centrale (cm, meta')",
    "outer": "Bordo esterno (cm, meta')",
    "spessore": "Spessore",
    "liscia": "Liscia orientamento (iterazioni)",
    "centrale": "Includi fascia centrale",
    "modo": "Modo: 0 Disegna 1 Scia 2 Disegna+cancella 3 Manuale",
    "inizio": "Fotogramma inizio",
    "durata": "Durata (fotogrammi)",
    "scia": "Lunghezza scia (0-1)",
    "start": "Start manuale (0-1)",
    "end": "End manuale (0-1)",
}


def build(ng, collection=None, mat_esterno=None, mat_interno=None):
    """Svuota e ricostruisce la logica del gruppo. Non conserva i valori:
    per quello usare ``snapshot`` / ``restore``."""
    ng.nodes.clear()
    _ensure_interface(ng)
    ng["sicim_nodes_version"] = NODES_VERSION
    b = _B(ng)

    # ================================================================ 0. PARAMETRI
    b.section("0 · PARAMETRI — modificali dal pannello N › SICIM Linea", -3400, 600, C_PARAM)
    P = {}
    y = 0
    for key, (kind, default) in PARAMS.items():
        lab = PARAM_LABELS[key]
        if kind == "VALUE":
            nd = b.n("ShaderNodeValue", 0, y, name="PAR_" + key, label=lab)
            nd.outputs[0].default_value = default
        elif kind == "BOOL":
            nd = b.n("FunctionNodeInputBool", 0, y, name="PAR_" + key, label=lab, boolean=default)
        else:
            nd = b.n("FunctionNodeInputInt", 0, y, name="PAR_" + key, label=lab, integer=default)
        nd.width = 260
        P[key] = nd.outputs[0]
        y -= 110

    # ================================================================ 1. PUNTI -> CURVA
    b.section("1 · PUNTI → CURVA — gli empty (ordinati per nome) diventano i punti di una Bezier. "
              "Asse Z (freccia) = direzione della curva, asse Y = faccia, scala X = larghezza, scala Z (tasto S) = lunghezza maniglie", -2950, 1500, C_INPUT)
    ci = b.n("GeometryNodeCollectionInfo", 0, 0, name="PAR_punti", label="Empty della linea", transform_space="RELATIVE")
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = False
    if collection is not None:
        ci.inputs["Collection"].default_value = collection
    rot = b.n("GeometryNodeInputInstanceRotation", 0, -260)
    rv = b.n("FunctionNodeRotateVector", 200, -260, label="Asse Y dell'empty (faccia)")
    rv.inputs["Vector"].default_value = (0.0, 1.0, 0.0)
    b.ln(rot.outputs["Rotation"], rv.inputs["Rotation"])
    rvy = b.n("FunctionNodeRotateVector", 200, -140, label="Asse Z dell'empty (direzione)")
    rvy.inputs["Vector"].default_value = (0.0, 0.0, 1.0)
    b.ln(rot.outputs["Rotation"], rvy.inputs["Rotation"])
    sc = b.n("GeometryNodeInputInstanceScale", 0, -420)
    sep = b.n("ShaderNodeSeparateXYZ", 200, -420, label="X larghezza · Z maniglie")
    b.ln(sc.outputs["Scale"], sep.inputs[0])
    g = b.store(ci.outputs["Instances"], "FLOAT_VECTOR", "INSTANCE", A_UP, rv.outputs[0], 420, 0, label="Salva 'up' (faccia)")
    g = b.store(g, "FLOAT_VECTOR", "INSTANCE", A_DIR, rvy.outputs[0], 620, 0, label="Salva direzione")
    g = b.store(g, "FLOAT", "INSTANCE", A_TENSION, sep.outputs["Z"], 820, 0, label="Salva tensione")
    itp = b.n("GeometryNodeInstancesToPoints", 1020, 0, label="Empty → punti (raggio = larghezza)")
    b.ln(g, itp.inputs["Instances"])
    b.ln(sep.outputs["X"], itp.inputs["Radius"])
    ptc = b.n("GeometryNodePointsToCurves", 1220, 0)
    b.ln(itp.outputs["Points"], ptc.inputs["Points"])
    spt = b.n("GeometryNodeCurveSplineType", 1420, 0, spline_type="BEZIER")
    b.ln(ptc.outputs["Curves"], spt.inputs["Curve"])
    sht = b.n("GeometryNodeCurveSetHandles", 1620, 0, handle_type="FREE", label="Maniglie libere")
    b.ln(spt.outputs["Curve"], sht.inputs["Curve"])
    curve_pts = b.reroute(sht.outputs["Curve"], 1840, -40)

    # ================================================================ 2. MANIGLIE
    b.section("2 · MANIGLIE — direzione = asse Z dell'empty (allineato in automatico dall'addon, libero sulle estremita'), "
              "lunghezza = distanza × scala Z × 0.39 (0 = spigolo, 1 = curva morbida)", -2950, 650, C_CALC)
    idx = b.n("GeometryNodeInputIndex", 0, 0).outputs[0]
    pos = b.n("GeometryNodeInputPosition", 0, -120).outputs[0]
    dsz = b.n("GeometryNodeAttributeDomainSize", 0, -240, component="CURVE")
    b.ln(ptc.outputs["Curves"], dsz.inputs["Geometry"])
    last = b.math("SUBTRACT", dsz.outputs["Point Count"], 1.0, 200, -240, label="Ultimo indice")
    i_prev = b.math("MAXIMUM", b.math("SUBTRACT", idx, 1.0, 200, 0, label="i - 1"), 0.0, 400, 0, label="Indice precedente")
    i_next = b.math("MINIMUM", b.math("ADD", idx, 1.0, 200, -120, label="i + 1"), last, 400, -120, label="Indice successivo")
    fp = b.n("GeometryNodeFieldAtIndex", 600, 0, data_type="FLOAT_VECTOR", domain="POINT", label="Posizione precedente")
    b.ln(pos, fp.inputs["Value"]); b.ln(i_prev, fp.inputs["Index"])
    fn = b.n("GeometryNodeFieldAtIndex", 600, -180, data_type="FLOAT_VECTOR", domain="POINT", label="Posizione successiva")
    b.ln(pos, fn.inputs["Value"]); b.ln(i_next, fn.inputs["Index"])
    prev, nxt = fp.outputs[0], fn.outputs[0]
    direc = b.vmath("NORMALIZE", b.attr("FLOAT_VECTOR", A_DIR, 800, 0, label="Direzione (asse Z empty)"), None, 1000, 0, label="Direzione maniglie")
    tens = b.attr("FLOAT", A_TENSION, 600, -360, label="Tensione")
    kt = b.math("MULTIPLY", tens, HANDLE_K, 800, -360, label="tensione × 0.39")
    r_len = b.math("MULTIPLY", b.vmath("DISTANCE", nxt, pos, 800, -180), kt, 1000, -180, label="Lunghezza destra")
    l_len = b.math("MULTIPLY", b.vmath("DISTANCE", pos, prev, 800, -480), kt, 1000, -400, label="Lunghezza sinistra")
    right = b.vmath("ADD", pos, b.vmath("SCALE", direc, r_len, 1200, -100), 1400, -100, label="Maniglia destra")
    left = b.vmath("SUBTRACT", pos, b.vmath("SCALE", direc, l_len, 1200, -300), 1400, -300, label="Maniglia sinistra")
    shl = b.n("GeometryNodeSetCurveHandlePositions", 1600, 0, mode="LEFT")
    b.ln(curve_pts, shl.inputs["Curve"]); b.ln(left, shl.inputs["Position"])
    shr = b.n("GeometryNodeSetCurveHandlePositions", 1800, 0, mode="RIGHT")
    b.ln(shl.outputs["Curve"], shr.inputs["Curve"]); b.ln(right, shr.inputs["Position"])
    # risoluzione alta: con il default (12) ogni tratto diventa una spezzata
    # di corde lunghe e la tangente "scatta", rendendo il nastro ondulato
    sres = b.n("GeometryNodeSetSplineResolution", 2000, 0, label="Risoluzione Bezier alta")
    sres.inputs["Resolution"].default_value = 256
    b.ln(shr.outputs["Curve"], sres.inputs["Curve"])

    # ================================================================ 3. ORIENTAMENTO
    b.section("3 · ORIENTAMENTO — larghezza del nastro = asse Y dell'empty × Tangente, "
              "levigata e salvata PRIMA del taglio (cosi' non cambia durante l'animazione)", -600, 800, C_CALC)
    base = b.resample_length(sres.outputs["Curve"], 0.02, 0, 0, label="Campionamento fitto (2 cm)")
    tan = b.n("GeometryNodeInputTangent", 0, -200).outputs[0]
    upv = b.attr("FLOAT_VECTOR", A_UP, 0, -300, label="'up' interpolato")
    w = b.vmath("NORMALIZE", b.vmath("CROSS_PRODUCT", upv, tan, 200, -220, label="faccia × Tangente"), None, 400, -220)
    blur = b.n("GeometryNodeBlurAttribute", 600, -220, data_type="FLOAT_VECTOR", label="Liscia orientamento")
    b.ln(w, blur.inputs["Value"]); b.ln(P["liscia"], blur.inputs["Iterations"])
    oriented = b.store(base, "FLOAT_VECTOR", "POINT", A_NRM, blur.outputs[0], 800, 0, label="Salva direzione larghezza")

    # ================================================================ 4. TEMPO
    b.section("4 · TEMPO → START / END — t = (frame - inizio) / durata, passato nella curva di velocita'. "
              "Il Modo sceglie come t diventa il tratto visibile", -2800, -400, C_TIME)
    st = b.n("GeometryNodeInputSceneTime", 0, 0)
    dur = b.math("MAXIMUM", P["durata"], 1.0, 200, -160, label="Durata (min 1)")
    t = b.math("DIVIDE", b.math("SUBTRACT", st.outputs["Frame"], P["inizio"], 200, 0, label="frame - inizio"),
               dur, 400, 0, clamp=True, label="t (0-1)")
    fc = b.n("ShaderNodeFloatCurve", 600, 0, name="PAR_velocita", label="Curva di velocita' (X tempo, Y avanzamento)")
    fc.width = 260
    fc.inputs["Factor"].default_value = 1.0
    b.ln(t, fc.inputs["Value"])
    p = b.math("ADD", fc.outputs[0], 0.0, 920, 0, clamp=True, label="Avanzamento p")
    e1 = b.math("MULTIPLY", p, b.math("ADD", P["scia"], 1.0, 920, -200, label="1 + scia"), 1120, -200, label="Scia: End = p·(1+scia)")
    s1 = b.math("SUBTRACT", e1, P["scia"], 1320, -200, label="Scia: Start = End - scia")
    p2 = b.math("MULTIPLY", p, 2.0, 1120, -400, label="2p")
    e2 = b.math("MINIMUM", p2, 1.0, 1320, -400, label="D+C: End")
    s2 = b.math("MAXIMUM", b.math("SUBTRACT", p2, 1.0, 1320, -560, label="2p - 1"), 0.0, 1520, -560, label="D+C: Start")

    def iswitch(vals, x, y, label):
        nd = b.n("GeometryNodeIndexSwitch", x, y, data_type="FLOAT", label=label)
        while len(nd.index_switch_items) < len(vals):
            nd.index_switch_items.new()
        b.ln(P["modo"], nd.inputs["Index"])
        for i, v in enumerate(vals):
            b._in(nd.inputs[i + 1], v)
        return nd.outputs[0]

    S = b.math("ADD", iswitch([0.0, s1, s2, P["start"]], 1720, 0, "Start per modo (0/1/2/3)"), 0.0, 1920, 0, clamp=True, label="START")
    E = b.math("ADD", iswitch([p, e1, e2, P["end"]], 1720, -300, "End per modo (0/1/2/3)"), 0.0, 1920, -300, clamp=True, label="END")
    visible = b.n("FunctionNodeCompare", 2120, -150, data_type="FLOAT", operation="GREATER_THAN", label="Tratto visibile?")
    b.ln(b.math("SUBTRACT", E, S, 1920, -480, label="End - Start"), visible.inputs[0])
    visible.inputs[1].default_value = 0.0005

    # ================================================================ 5. TAGLIO
    b.section("5 · TAGLIO — tiene solo il tratto tra Start ed End, ricampiona ogni 5 cm "
              "e applica la direzione salvata come normale", 750, 800, C_CALC)
    trim = b.n("GeometryNodeTrimCurve", 0, 0, mode="FACTOR")
    b.ln(oriented, trim.inputs[0]); b.ln(S, trim.inputs[2]); b.ln(E, trim.inputs[3])
    rs = b.resample_length(trim.outputs["Curve"], 0.05, 200, 0, label="Ricampiona (5 cm)")
    scn = b.n("GeometryNodeSetCurveNormal", 400, 0)
    scn.inputs["Mode"].default_value = "Free"
    b.ln(rs, scn.inputs["Curve"])
    b.ln(b.vmath("NORMALIZE", b.attr("FLOAT_VECTOR", A_NRM, 0, -220, label="Direzione larghezza"), None, 200, -220),
         scn.inputs["Normal"])
    curve = b.reroute(scn.outputs["Curve"], 620, -40, label="Percorso visibile")

    # ================================================================ 6. PROFILO
    b.section("6 · PROFILO — tre segmenti affiancati: laterale | centrale | laterale "
              "(centimetri / 100 = metri)", -150, -400, C_MESH)
    mid = b.math("DIVIDE", P["mid"], 100.0, 0, 0, label="mid (m)")
    out = b.math("DIVIDE", P["outer"], 100.0, 0, -160, label="outer (m)")
    nmid = b.math("MULTIPLY", mid, -1.0, 200, -320, label="-mid")
    nout = b.math("MULTIPLY", out, -1.0, 200, -480, label="-outer")

    def xvec(v, x, y):
        nd = b.n("ShaderNodeCombineXYZ", x, y)
        nd.hide = True
        b.ln(v, nd.inputs[0])
        return nd.outputs[0]

    v_mid, v_out = xvec(mid, 400, 0), xvec(out, 400, -80)
    v_nmid, v_nout = xvec(nmid, 400, -320), xvec(nout, 400, -400)

    def line(a, c, x, y, label):
        nd = b.n("GeometryNodeCurvePrimitiveLine", x, y, label=label)
        b.ln(a, nd.inputs["Start"]); b.ln(c, nd.inputs["End"])
        return nd.outputs[0]

    prof_a = line(v_mid, v_out, 600, 0, "Laterale +")
    prof_b = line(v_nout, v_nmid, 600, -200, "Laterale -")
    prof_c = line(v_nmid, v_mid, 600, -400, "Centrale")

    # ================================================================ 7. NASTRO
    b.section("7 · NASTRO — Curve to Mesh (scala = larghezza del punto) ed estrusione unica: "
              "laterali spessore/20 (Esterno), centrale spessore/40 incassata a meta' (Interno)", 1600, 0, C_MESH)
    radius = b.n("GeometryNodeInputRadius", 0, 200).outputs[0]

    def c2m(prof, x, y, label):
        nd = b.n("GeometryNodeCurveToMesh", x, y, label=label)
        b.ln(curve, nd.inputs["Curve"]); b.ln(prof, nd.inputs["Profile Curve"]); b.ln(radius, nd.inputs["Scale"])
        return nd.outputs[0]

    def join(socks, x, y, label=None):
        nd = b.n("GeometryNodeJoinGeometry", x, y, label=label)
        for s in reversed(socks):
            b.ln(s, nd.inputs[0])
        return nd.outputs[0]

    def extrude(m, scale, x, y, label):
        # Individual = False: le facce vengono estruse come un'unica superficie
        nd = b.n("GeometryNodeExtrudeMesh", x, y, mode="FACES", label=label)
        nd.inputs["Individual"].default_value = False
        b.ln(m, nd.inputs["Mesh"]); b.ln(scale, nd.inputs["Offset Scale"])
        return nd.outputs["Mesh"]

    def flip(m, x, y):
        # il fondo e' la superficie originale: la giriamo verso l'esterno
        nd = b.n("GeometryNodeFlipFaces", x, y, label="Fondo (girato)")
        b.ln(m, nd.inputs["Mesh"])
        return nd.outputs[0]

    def weld(m, x, y):
        # salda fondo e pareti: un solo corpo chiuso, niente cuciture
        nd = b.n("GeometryNodeMergeByDistance", x, y, label="Salda")
        nd.inputs["Distance"].default_value = 0.0001
        b.ln(m, nd.inputs["Geometry"])
        return nd.outputs[0]

    def set_mat(m, name, mat, x, y, label):
        nd = b.n("GeometryNodeSetMaterial", x, y, name=name, label=label)
        b.ln(m, nd.inputs["Geometry"])
        if mat is not None:
            nd.inputs["Material"].default_value = mat
        return nd.outputs[0]

    m_a = c2m(prof_a, 0, 0, "Superficie laterale +")
    m_b = c2m(prof_b, 0, -160, "Superficie laterale -")
    m_c = c2m(prof_c, 0, -420, "Superficie centrale")
    s20 = b.math("DIVIDE", P["spessore"], 20.0, 0, -620, label="spessore / 20")
    s40 = b.math("DIVIDE", P["spessore"], 40.0, 0, -780, label="spessore / 40")
    s80 = b.math("DIVIDE", P["spessore"], 80.0, 0, -940, label="spessore / 80")

    lat = join([m_a, m_b], 220, -60)
    lat = join([extrude(lat, s20, 420, 0, "Estrudi laterali"), flip(lat, 420, -200)], 640, -60, label="Chiudi fondo")
    lat = weld(lat, 840, -60)
    lat = set_mat(lat, "PAR_mat_esterno", mat_esterno, 1040, -60, "Materiale fasce esterne")

    nrm = b.n("GeometryNodeInputNormal", 220, -620)
    spos = b.n("GeometryNodeSetPosition", 420, -420, label="Incassa al centro")
    b.ln(m_c, spos.inputs["Geometry"])
    b.ln(b.vmath("SCALE", nrm.outputs[0], s80, 420, -620), spos.inputs["Offset"])
    cen = join([extrude(spos.outputs[0], s40, 620, -420, "Estrudi centrale"), flip(spos.outputs[0], 620, -620)], 840, -420, label="Chiudi fondo")
    cen = weld(cen, 1040, -420)
    cen = set_mat(cen, "PAR_mat_interno", mat_interno, 1240, -420, "Materiale fascia centrale")
    allm = join([lat, cen], 1440, -200, label="Unisci fasce")
    swc = b.n("GeometryNodeSwitch", 1640, -100, input_type="GEOMETRY", label="Fascia centrale si/no")
    b.ln(P["centrale"], swc.inputs["Switch"])
    b.ln(lat, swc.inputs["False"])
    b.ln(allm, swc.inputs["True"])
    allm = swc.outputs[0]

    # ================================================================ 8. FINITURA
    b.section("8 · FINITURA — smooth con spigoli vivi oltre 30°, "
              "nessuna geometria quando il tratto visibile e' nullo", 3750, 0, C_OUT)
    sm = b.n("GeometryNodeSetShadeSmooth", 0, 0, domain="FACE", label="Tutto smooth")
    b.ln(allm, sm.inputs["Mesh"])
    sharp = b.n("GeometryNodeSetShadeSmooth", 200, 0, domain="EDGE", label="Spigoli vivi")
    b.ln(sm.outputs[0], sharp.inputs["Mesh"])
    sharp.inputs["Shade Smooth"].default_value = False
    ea = b.n("GeometryNodeInputMeshEdgeAngle", 0, -220)
    cmp = b.n("FunctionNodeCompare", 200, -220, data_type="FLOAT", operation="GREATER_THAN", label="Angolo > 30°")
    b.ln(ea.outputs["Unsigned Angle"], cmp.inputs[0])
    cmp.inputs[1].default_value = 0.524
    b.ln(cmp.outputs[0], sharp.inputs["Selection"])
    sw = b.n("GeometryNodeSwitch", 400, 0, input_type="GEOMETRY", label="Mostra se visibile")
    b.ln(visible.outputs[0], sw.inputs["Switch"])
    b.ln(sharp.outputs[0], sw.inputs["True"])

    # ================================================================ 9. ESTREMI
    b.section("9 · ESTREMI — inizio e fine del tratto visibile: 3 vertici sciolti ciascuno (non si renderizzano), "
              "sempre i primi della mesh. Gli empty <linea>_Inizio / _Fine vi sono imparentati e seguono il nastro", 3750, -500, C_OUT)
    ends = []
    for j, (fac, lab) in enumerate(((S, "Inizio"), (E, "Fine"))):
        y0 = -j * 600
        smp = b.n("GeometryNodeSampleCurve", 200, y0, data_type="FLOAT_VECTOR", mode="FACTOR", label=f"Campiona {lab}")
        b.ln(oriented, smp.inputs["Curves"])
        b.ln(fac, smp.inputs["Factor"])
        b.ln(b.attr("FLOAT_VECTOR", A_NRM, 0, y0 - 200, label="Direzione larghezza"), smp.inputs["Value"])
        z = b.vmath("NORMALIZE", smp.outputs["Tangent"], None, 400, y0 - 100, label="Z = direzione")
        wdir = smp.outputs["Value"]
        xw = b.vmath("SUBTRACT", wdir, b.vmath("SCALE", z, b.vmath("DOT_PRODUCT", wdir, z, 400, y0 - 300), 600, y0 - 300), 800, y0 - 200)
        x = b.vmath("NORMALIZE", xw, None, 1000, y0 - 200, label="X = larghezza")
        y = b.vmath("CROSS_PRODUCT", z, x, 1200, y0 - 200, label="Y = faccia")
        # triangolo -X-Y, X-Y, 2Y: baricentro sul punto, primo lato lungo X, normale = Z.
        # Il parent Vertex 3 di Blender prende X dal primo lato e Z dalla normale,
        # quindi l'empty ha esattamente gli assi del nastro.
        v0 = b.vmath("SCALE", b.vmath("ADD", x, y, 1200, y0 - 350), -1.0, 1400, y0 - 350, label="-X-Y")
        v1 = b.vmath("SUBTRACT", x, y, 1400, y0 - 450, label="X-Y")
        v2 = b.vmath("SCALE", y, 2.0, 1400, y0 - 550, label="2Y")
        isw = b.n("GeometryNodeIndexSwitch", 1600, y0 - 150, data_type="VECTOR", label="Triangolo (baricentro = punto)")
        while len(isw.index_switch_items) < 3:
            isw.index_switch_items.new()
        b.ln(b.n("GeometryNodeInputIndex", 1400, y0 - 100).outputs[0], isw.inputs["Index"])
        for k, v in enumerate((v0, v1, v2)):
            b.ln(v, isw.inputs[k + 1])
        posv = b.vmath("ADD", smp.outputs["Position"], b.vmath("SCALE", isw.outputs[0], END_SIZE, 1800, y0 - 150), 2000, y0, label=f"Posizione {lab}")
        pts = b.n("GeometryNodePoints", 2200, y0, label=f"Vertici {lab}")
        pts.inputs["Count"].default_value = 3
        b.ln(posv, pts.inputs["Position"])
        ptv = b.n("GeometryNodePointsToVertices", 2400, y0)
        b.ln(pts.outputs[0], ptv.inputs["Points"])
        ends.append(ptv.outputs[0])
    final = join(ends + [sw.outputs[0]], 2650, 0, label="Estremi per primi, poi il nastro")

    b.frame = None
    b.ox = b.oy = 0
    gout = b.n("NodeGroupOutput", 6700, 0)
    b.n("NodeGroupInput", -3800, 600)
    b.ln(final, gout.inputs[0])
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
    if PARAMS[key][0] == "BOOL":
        return nd.boolean
    return nd.outputs[0].default_value


def set_param(ng, key, value):
    nd = param_node(ng, key)
    if nd is None:
        return
    if PARAMS[key][0] == "INT":
        nd.integer = int(value)
    elif PARAMS[key][0] == "BOOL":
        nd.boolean = bool(value)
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
