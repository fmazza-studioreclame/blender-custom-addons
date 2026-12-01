# SPDX-License-Identifier: GPL-3.0-or-later
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty

from . import core, nodes, shapes


def _g(key):
    def get(self):
        return nodes.get_param(core.line_group(self.id_data), key)
    return get


def _s(key):
    def set_(self, value):
        nodes.set_param(core.line_group(self.id_data), key, value)
        self.id_data.update_tag()
    return set_


def _curve_poll(self, ob):
    return ob.type == "CURVE"


MODES = [
    ("0", "Disegna", "La linea si disegna dall'inizio alla fine e poi resta visibile", "GREASEPENCIL", 0),
    ("1", "Scia", "Un tratto di lunghezza fissa entra, percorre tutto il tracciato ed esce dalla fine", "FORCE_FORCE", 1),
    ("2", "Disegna e cancella", "Nella prima meta' del tempo la linea si disegna, nella seconda la coda la cancella", "LOOP_FORWARDS", 2),
    ("3", "Manuale", "Usa i valori Start / End che imposti o animi a mano", "KEYFRAME", 3),
]


def _get_mode(self):
    return int(nodes.get_param(core.line_group(self.id_data), "modo"))


def _set_mode(self, value):
    nodes.set_param(core.line_group(self.id_data), "modo", value)
    self.id_data.update_tag()


def _get_sx(self):
    return self.id_data.scale.x


def _set_sx(self, v):
    self.id_data.scale.x = v


def _get_free(self):
    return core.is_free(self.id_data)


def _set_free(self, v):
    line = core.line_of_point(self.id_data, bpy.context.scene)
    if line and core.is_bound(line):
        return
    core.set_free(self.id_data, v)
    if line:
        core.align_line(line, force=True)


def _get_sy(self):
    return self.id_data.scale.z


def _set_sy(self, v):
    self.id_data.scale.z = v


class SICIM_LineaProps(bpy.types.PropertyGroup):
    is_linea: BoolProperty(name="E' una linea SICIM", default=False, options={"HIDDEN"})
    is_punto: BoolProperty(name="E' un punto SICIM", default=False, options={"HIDDEN"})
    sorgente: PointerProperty(
        name="Curva sorgente", type=bpy.types.Object, poll=_curve_poll,
        description="Curva da cui vengono generati i punti. Modificala liberamente, poi premi 'Rigenera punti'",
    )
    vincolata: BoolProperty(
        name="Vincolata alla forma", default=False, options={"HIDDEN"},
        description="La posizione dei punti viene dai parametri della forma: gli empty si possono solo torcere",
    )

    # ---- forma
    mid: FloatProperty(
        name="Fascia centrale", get=_g("mid"), set=_s("mid"), min=0.0, soft_max=100.0,
        description="Meta' larghezza della fascia centrale (colore Interno), in centesimi di metro",
    )
    outer: FloatProperty(
        name="Bordo esterno", get=_g("outer"), set=_s("outer"), min=0.0, soft_max=200.0,
        description="Meta' larghezza totale del nastro, fino al bordo esterno, in centesimi di metro. Deve essere maggiore della fascia centrale",
    )
    spessore: FloatProperty(
        name="Spessore", get=_g("spessore"), set=_s("spessore"), min=0.0, soft_max=10.0,
        description="Spessore del nastro. Le fasce laterali sono spesse il doppio di quella centrale, che resta incassata al centro",
    )
    centrale: BoolProperty(
        name="Fascia centrale", get=_g("centrale"), set=_s("centrale"),
        description="Includi la fascia centrale (materiale Interno). Se disattiva restano solo le due fasce esterne, separate",
    )
    liscia: IntProperty(
        name="Liscia orientamento", get=_g("liscia"), set=_s("liscia"), min=0, soft_max=500,
        description="Ammorbidisce le rotazioni del nastro tra un punto e l'altro. 0 = rotazione lineare, valori alti = transizioni piu' dolci e lunghe",
    )

    # ---- animazione
    modo: EnumProperty(
        name="Modalita'", items=MODES, get=_get_mode, set=_set_mode,
        description="Come la linea appare e scompare nel tempo",
    )
    inizio: FloatProperty(
        name="Fotogramma inizio", get=_g("inizio"), set=_s("inizio"), step=100, precision=0,
        description="Fotogramma in cui parte l'animazione di questa linea",
    )
    durata: FloatProperty(
        name="Durata (fotogrammi)", get=_g("durata"), set=_s("durata"), min=1.0, step=100, precision=0,
        description="Quanti fotogrammi dura l'animazione. A 24 fps, 48 fotogrammi = 2 secondi",
    )
    scia: FloatProperty(
        name="Lunghezza scia", get=_g("scia"), set=_s("scia"), min=0.0, max=1.0, subtype="FACTOR",
        description="Solo in modalita' Scia: lunghezza del tratto visibile, come frazione dell'intero tracciato",
    )
    start: FloatProperty(
        name="Start", get=_g("start"), set=_s("start"), min=0.0, max=1.0, subtype="FACTOR",
        description="Solo in modalita' Manuale: dove inizia il tratto visibile (0 = inizio del tracciato)",
    )
    end: FloatProperty(
        name="End", get=_g("end"), set=_s("end"), min=0.0, max=1.0, subtype="FACTOR",
        description="Solo in modalita' Manuale: dove finisce il tratto visibile (1 = fine del tracciato)",
    )

    # ---- punto
    larghezza: FloatProperty(
        name="Larghezza", get=_get_sx, set=_set_sx, min=0.0, soft_max=3.0,
        description="Larghezza del nastro in questo punto (1 = normale). Agisce anche sullo spessore delle fasce",
    )
    direzione_libera: BoolProperty(
        name="Direzione libera", get=_get_free, set=_set_free,
        description=("Attivo: l'empty si ruota liberamente e il suo asse Z (la freccia) decide la direzione della linea in questo punto "
                     "(le estremita' lo sono sempre). Disattivo: l'empty si allinea da solo alla curva e puoi solo torcerlo (R Z Z)"),
    )
    tensione: FloatProperty(
        name="Maniglie", get=_get_sy, set=_set_sy, min=0.0, soft_max=2.0,
        description=("Lunghezza delle maniglie della curva in questo punto (= scala dell'empty, tasto S): "
                     "0 = spigolo vivo, 1 = curva morbida, oltre 1 = curva piu' ampia"),
    )


def _rebuild(self, context):
    if self.attiva:
        shapes.rebuild(self.id_data)


def _P(cls, **kw):
    return cls(update=_rebuild, **kw)


class SICIM_FormaProps(bpy.types.PropertyGroup):
    """Parametri di una curva creata con 'Nuova da forma'. Restano sull'oggetto curva:
    cambiandoli la curva si ricostruisce e le linee vincolate la seguono."""
    attiva: BoolProperty(name="Forma parametrica", default=False, options={"HIDDEN"})
    tipo: EnumProperty(name="Forma", update=_rebuild, items=[
        ("SPIRALE", "Spirale", "Elica con raggio e passo che possono cambiare dall'inizio alla fine", "FORCE_VORTEX", 0),
        ("SINUSOIDE", "Sinusoide", "Onda lungo l'asse X, con ampiezza che puo' crescere o calare", "IPO_SINE", 1),
        ("ELLISSE", "Cerchio / ellisse", "Cerchio, ellisse o arco nel piano XY", "MESH_CIRCLE", 2),
    ])
    tilt: FloatProperty(
        name="Tilt", default=90.0, soft_min=-180.0, soft_max=180.0, step=500, update=_rebuild,
        description="Rotazione del nastro attorno al percorso, in gradi (90 = nastro disteso). Si somma alla torsione dei singoli punti",
    )
    # spirale
    raggio_iniziale: _P(FloatProperty, name="Raggio iniziale", default=2.0, min=0.0, unit="LENGTH",
                        description="Raggio della spirale al primo punto")
    raggio_finale: _P(FloatProperty, name="Raggio finale", default=2.0, min=0.0, unit="LENGTH",
                      description="Raggio della spirale all'ultimo punto: diverso dall'iniziale per una spirale che si apre o si chiude")
    passo_iniziale: _P(FloatProperty, name="Passo iniziale", default=1.0, unit="LENGTH",
                       description="Salita per giro all'inizio (0 = spirale piatta, negativo = scende)")
    passo_finale: _P(FloatProperty, name="Passo finale", default=1.0, unit="LENGTH",
                     description="Salita per giro alla fine: diverso dall'iniziale per una spirale che accelera o rallenta in altezza")
    giri: _P(FloatProperty, name="Giri", default=3.0, min=0.05, soft_max=20.0, description="Numero di giri completi")
    punti_giro: _P(IntProperty, name="Punti per giro", default=8, min=3, max=64,
                   description="Quanti empty per ogni giro: piu' punti = forma piu' fedele ma piu' empty da gestire")
    profilo: _P(FloatProperty, name="Profilo", default=1.0, min=0.1, soft_max=4.0,
                description=("Come il raggio passa dall'iniziale al finale. 1 = cono dritto; "
                             "oltre 1 il raggio cala in fretta alla base e piano verso la cima, per una sagoma morbida "
                             "(circa 2 per le proporzioni del biglietto, raggi 72 / 28 / 12); sotto 1 il contrario"))
    coda_lunghezza: _P(FloatProperty, name="Coda", default=0.0, min=0.0, soft_max=30.0, unit="LENGTH",
                       description=("Lunghezza di un tratto d'ingresso prima del primo giro, che arriva tangente alla spirale. "
                                    "0 = nessuna coda"))
    coda_curva: _P(FloatProperty, name="Curva coda", default=0.0, soft_min=-180.0, soft_max=180.0,
                   description="Quanto si piega la coda sul piano orizzontale, in gradi: 0 = dritta, valori alti = un arco ampio come nel biglietto")
    orario: _P(BoolProperty, name="Senso orario", default=False, description="Gira in senso orario visto dall'alto")
    # sinusoide
    lunghezza: _P(FloatProperty, name="Lunghezza", default=10.0, min=0.01, unit="LENGTH", description="Lunghezza totale lungo l'asse X")
    ampiezza_iniziale: _P(FloatProperty, name="Ampiezza iniziale", default=1.0, unit="LENGTH", description="Altezza dell'onda all'inizio")
    ampiezza_finale: _P(FloatProperty, name="Ampiezza finale", default=1.0, unit="LENGTH", description="Altezza dell'onda alla fine")
    frequenza: _P(FloatProperty, name="Frequenza (onde)", default=2.0, min=0.05, soft_max=20.0, description="Quante onde complete sulla lunghezza")
    fase: _P(FloatProperty, name="Fase", default=0.0, soft_min=-180.0, soft_max=180.0, description="Spostamento dell'onda, in gradi")
    punti_onda: _P(IntProperty, name="Punti per onda", default=8, min=4, max=64, description="Quanti empty per ogni onda")
    verticale: _P(BoolProperty, name="Onda verticale", default=False, description="L'onda sale e scende in Z invece di oscillare in Y")
    # ellisse
    raggio_x: _P(FloatProperty, name="Raggio X", default=3.0, min=0.0, unit="LENGTH", description="Semiasse lungo X (uguale a Raggio Y = cerchio)")
    raggio_y: _P(FloatProperty, name="Raggio Y", default=3.0, min=0.0, unit="LENGTH", description="Semiasse lungo Y")
    angolo_inizio: _P(FloatProperty, name="Angolo inizio", default=0.0, soft_min=-360.0, soft_max=360.0, description="Dove inizia l'arco, in gradi")
    angolo_fine: _P(FloatProperty, name="Angolo fine", default=360.0, soft_min=-360.0, soft_max=720.0,
                    description="Dove finisce l'arco, in gradi (360 = giro completo; oltre 360 si sovrappone)")
    punti_ellisse: _P(IntProperty, name="Punti", default=9, min=3, max=128,
                      description="Numero di empty sull'arco (col giro completo primo e ultimo coincidono)")

    KEYS = {
        "SPIRALE": ("raggio_iniziale", "raggio_finale", "profilo", "passo_iniziale", "passo_finale", "giri", "punti_giro",
                    "orario", "coda_lunghezza", "coda_curva"),
        "SINUSOIDE": ("lunghezza", "ampiezza_iniziale", "ampiezza_finale", "frequenza", "fase", "punti_onda", "verticale"),
        "ELLISSE": ("raggio_x", "raggio_y", "angolo_inizio", "angolo_fine", "punti_ellisse"),
    }

    def draw(self, lay):
        lay.prop(self, "tipo")
        col = lay.column(align=True)
        for k in self.KEYS[self.tipo]:
            col.prop(self, k)
        lay.prop(self, "tilt")


class SICIM_SceneProps(bpy.types.PropertyGroup):
    allinea: BoolProperty(
        name="Allinea punti alla curva", default=True,
        description=("Quando sposti i punti, gli empty non liberi ruotano da soli per seguire la curva, "
                     "conservando la torsione. Disattivalo solo per lavorare sulle rotazioni a mano"),
    )
    mostra_numeri: BoolProperty(
        name="Mostra nomi punti", default=False,
        description="Mostra il nome di ogni punto nella viewport, per capire l'ordine lungo la linea",
        update=lambda self, ctx: [setattr(p, "show_name", self.mostra_numeri) for line in core.all_lines(ctx.scene) for p in core.points(line)],
    )


classes = (SICIM_LineaProps, SICIM_FormaProps, SICIM_SceneProps)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Object.sicim_linea = PointerProperty(type=SICIM_LineaProps)
    bpy.types.Scene.sicim_linea = PointerProperty(type=SICIM_SceneProps)
    bpy.types.Object.sicim_forma = PointerProperty(type=SICIM_FormaProps)


def unregister():
    del bpy.types.Object.sicim_forma
    del bpy.types.Scene.sicim_linea
    del bpy.types.Object.sicim_linea
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
