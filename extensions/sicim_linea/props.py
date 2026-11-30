# SPDX-License-Identifier: GPL-3.0-or-later
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty

from . import core, nodes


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
    core.set_free(self.id_data, v)
    line = core.line_of_point(self.id_data, bpy.context.scene)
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


classes = (SICIM_LineaProps, SICIM_SceneProps)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Object.sicim_linea = PointerProperty(type=SICIM_LineaProps)
    bpy.types.Scene.sicim_linea = PointerProperty(type=SICIM_SceneProps)


def unregister():
    del bpy.types.Scene.sicim_linea
    del bpy.types.Object.sicim_linea
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
