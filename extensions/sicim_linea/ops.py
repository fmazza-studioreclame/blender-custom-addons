# SPDX-License-Identifier: GPL-3.0-or-later
import math

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
from mathutils import Matrix


from . import core, nodes, shapes


def _line_or_report(op, context):
    line = core.active_line(context)
    if line is None:
        op.report({"WARNING"}, "Seleziona una linea SICIM o uno dei suoi punti")
    return line


class SICIM_OT_nuova_linea(bpy.types.Operator):
    bl_idname = "sicim_linea.nuova"
    bl_label = "Nuova linea dalla curva"
    bl_description = ("Crea una nuova linea SICIM che segue la curva selezionata: "
                      "genera un empty per ogni punto di controllo, con orientamento preso dal tilt della curva")
    bl_options = {"REGISTER", "UNDO"}

    copia_impostazioni: BoolProperty(
        name="Copia impostazioni dalla linea attiva", default=True,
        description="Se c'e' gia' una linea attiva, la nuova linea parte con la sua forma, i materiali e la curva di velocita'",
    )

    @classmethod
    def poll(cls, context):
        ob = context.active_object
        return ob is not None and ob.type == "CURVE"

    def execute(self, context):
        curve = context.active_object
        if not curve.data.splines:
            self.report({"ERROR"}, "La curva non ha spline")
            return {"CANCELLED"}
        if len(curve.data.splines) > 1:
            self.report({"WARNING"}, "La curva ha piu' spline: uso solo la prima")
        prev = None
        for ob in context.selected_objects:
            if core.is_line(ob):
                prev = ob
        line = core.create_line(context, curve)
        if prev and self.copia_impostazioni:
            core.duplicate_settings(prev, line)
        for ob in context.selected_objects:
            ob.select_set(False)
        line.select_set(True)
        context.view_layer.objects.active = line
        self.report({"INFO"}, f"Creata {line.name} con {len(core.points(line))} punti")
        return {"FINISHED"}


class SICIM_OT_curva_parametrica(bpy.types.Operator):
    bl_idname = "sicim_linea.curva_parametrica"
    bl_label = "Curva parametrica"
    bl_description = ("Crea un percorso di partenza da una forma geometrica (spirale, sinusoide, ellisse) nel cursore 3D. "
                      "I parametri si regolano nel pannello in basso a sinistra subito dopo la creazione")
    bl_options = {"REGISTER", "UNDO"}

    tipo: EnumProperty(name="Forma", items=[
        ("SPIRALE", "Spirale", "Elica con raggio e passo che possono cambiare dall'inizio alla fine", "FORCE_VORTEX", 0),
        ("SINUSOIDE", "Sinusoide", "Onda lungo l'asse X, con ampiezza che puo' crescere o calare", "IPO_SINE", 1),
        ("ELLISSE", "Cerchio / ellisse", "Cerchio, ellisse o arco nel piano XY", "MESH_CIRCLE", 2),
    ])
    crea_linea: BoolProperty(
        name="Crea subito la linea", default=True,
        description="Dopo la curva crea anche la linea SICIM con i suoi punti. Disattivalo per ritoccare prima la curva",
    )
    tilt: FloatProperty(
        name="Tilt", default=90.0, soft_min=-180.0, soft_max=180.0, step=500,
        description="Rotazione iniziale del nastro attorno al percorso, in gradi (90 = nastro disteso)",
    )
    # spirale
    raggio_iniziale: FloatProperty(name="Raggio iniziale", default=2.0, min=0.0, unit="LENGTH",
                                   description="Raggio della spirale al primo punto")
    raggio_finale: FloatProperty(name="Raggio finale", default=2.0, min=0.0, unit="LENGTH",
                                 description="Raggio della spirale all'ultimo punto: diverso dall'iniziale per una spirale che si apre o si chiude")
    passo_iniziale: FloatProperty(name="Passo iniziale", default=1.0, unit="LENGTH",
                                  description="Salita per giro all'inizio (0 = spirale piatta, negativo = scende)")
    passo_finale: FloatProperty(name="Passo finale", default=1.0, unit="LENGTH",
                                description="Salita per giro alla fine: diverso dall'iniziale per una spirale che accelera o rallenta in altezza")
    giri: FloatProperty(name="Giri", default=3.0, min=0.05, soft_max=20.0, description="Numero di giri completi")
    punti_giro: IntProperty(name="Punti per giro", default=8, min=3, max=64,
                            description="Quanti empty per ogni giro: piu' punti = forma piu' fedele ma piu' empty da gestire")
    orario: BoolProperty(name="Senso orario", default=False, description="Gira in senso orario visto dall'alto")
    # sinusoide
    lunghezza: FloatProperty(name="Lunghezza", default=10.0, min=0.01, unit="LENGTH", description="Lunghezza totale lungo l'asse X")
    ampiezza_iniziale: FloatProperty(name="Ampiezza iniziale", default=1.0, unit="LENGTH", description="Altezza dell'onda all'inizio")
    ampiezza_finale: FloatProperty(name="Ampiezza finale", default=1.0, unit="LENGTH", description="Altezza dell'onda alla fine")
    frequenza: FloatProperty(name="Frequenza (onde)", default=2.0, min=0.05, soft_max=20.0, description="Quante onde complete sulla lunghezza")
    fase: FloatProperty(name="Fase", default=0.0, soft_min=-180.0, soft_max=180.0, description="Spostamento dell'onda, in gradi")
    punti_onda: IntProperty(name="Punti per onda", default=8, min=4, max=64, description="Quanti empty per ogni onda")
    verticale: BoolProperty(name="Onda verticale", default=False, description="L'onda sale e scende in Z invece di oscillare in Y")
    # ellisse
    raggio_x: FloatProperty(name="Raggio X", default=3.0, min=0.0, unit="LENGTH", description="Semiasse lungo X (uguale a Raggio Y = cerchio)")
    raggio_y: FloatProperty(name="Raggio Y", default=3.0, min=0.0, unit="LENGTH", description="Semiasse lungo Y")
    angolo_inizio: FloatProperty(name="Angolo inizio", default=0.0, soft_min=-360.0, soft_max=360.0, description="Dove inizia l'arco, in gradi")
    angolo_fine: FloatProperty(name="Angolo fine", default=360.0, soft_min=-360.0, soft_max=720.0,
                               description="Dove finisce l'arco, in gradi (360 = giro completo; oltre 360 si sovrappone)")
    punti_ellisse: IntProperty(name="Punti", default=9, min=3, max=128,
                               description="Numero di empty sull'arco (col giro completo primo e ultimo coincidono)")

    def draw(self, context):
        lay = self.layout
        lay.prop(self, "tipo")
        col = lay.column(align=True)
        if self.tipo == "SPIRALE":
            for p in ("raggio_iniziale", "raggio_finale", "passo_iniziale", "passo_finale", "giri", "punti_giro", "orario"):
                col.prop(self, p)
        elif self.tipo == "SINUSOIDE":
            for p in ("lunghezza", "ampiezza_iniziale", "ampiezza_finale", "frequenza", "fase", "punti_onda", "verticale"):
                col.prop(self, p)
        else:
            for p in ("raggio_x", "raggio_y", "angolo_inizio", "angolo_fine", "punti_ellisse"):
                col.prop(self, p)
        lay.prop(self, "tilt")
        lay.prop(self, "crea_linea")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=320)

    def execute(self, context):
        if self.tipo == "SPIRALE":
            pts = shapes.spiral_points(self.raggio_iniziale, self.raggio_finale, self.passo_iniziale,
                                       self.passo_finale, self.giri, self.punti_giro, self.orario)
        elif self.tipo == "SINUSOIDE":
            pts = shapes.sine_points(self.lunghezza, self.ampiezza_iniziale, self.ampiezza_finale,
                                     self.frequenza, self.fase, self.punti_onda, self.verticale)
        else:
            pts = shapes.ellipse_points(self.raggio_x, self.raggio_y, self.angolo_inizio, self.angolo_fine, self.punti_ellisse)
        name = {"SPIRALE": "SICIM_Spirale", "SINUSOIDE": "SICIM_Sinusoide", "ELLISSE": "SICIM_Ellisse"}[self.tipo]
        curve = shapes.make_curve(context, name, pts, self.tilt, context.scene.cursor.location.copy())
        for ob in context.selected_objects:
            ob.select_set(False)
        curve.select_set(True)
        context.view_layer.objects.active = curve
        if self.crea_linea:
            context.view_layer.update()
            line = core.create_line(context, curve)
            curve.select_set(False)
            line.select_set(True)
            context.view_layer.objects.active = line
        return {"FINISHED"}


class SICIM_OT_ripristina(bpy.types.Operator):
    bl_idname = "sicim_linea.ripristina"
    bl_label = "Ripristina dalla curva"
    bl_description = ("Riporta i punti selezionati nella posizione e rotazione che hanno sulla curva sorgente. "
                      "Funziona finche' la linea ha lo stesso numero di punti della curva")
    bl_options = {"REGISTER", "UNDO"}

    scala: BoolProperty(
        name="Ripristina anche larghezza e maniglie", default=False,
        description="Riporta anche la scala dell'empty (larghezza dal raggio della curva, maniglie a 1)",
    )

    @classmethod
    def poll(cls, context):
        line = core.line_of_point(context.active_object, context.scene)
        if line is None:
            return False
        ok, msg = core.can_reset(line)
        if not ok:
            cls.poll_message_set(msg)
        return ok

    def execute(self, context):
        line = core.line_of_point(context.active_object, context.scene)
        sel = [o for o in context.selected_objects if o in core.points(line)]
        n = core.reset_points(line, sel, self.scala)
        self.report({"INFO"}, f"{n} punti ripristinati")
        return {"FINISHED"}


class SICIM_OT_rigenera(bpy.types.Operator):
    bl_idname = "sicim_linea.rigenera"
    bl_label = "Rigenera punti dalla curva"
    bl_description = ("Riposiziona i punti della linea sulla curva sorgente (anche dopo averla modificata). "
                      "Gli empty esistenti vengono riusati in ordine, cosi' le loro animazioni restano")
    bl_options = {"REGISTER", "UNDO"}

    mantieni_scala: BoolProperty(
        name="Mantieni larghezza e tensione", default=True,
        description="Conserva larghezza e tensione gia' impostate sui punti esistenti. Se disattivo, la larghezza riparte dal raggio della curva",
    )
    mantieni_rotazione: BoolProperty(
        name="Mantieni rotazioni", default=False,
        description="Conserva la rotazione dei punti esistenti invece di ricalcolarla da tangente e tilt della curva",
    )

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        line = _line_or_report(self, context)
        if not line:
            return {"CANCELLED"}
        src = line.sicim_linea.sorgente
        if src is None or src.type != "CURVE":
            self.report({"ERROR"}, "Imposta prima la curva sorgente")
            return {"CANCELLED"}
        pts = core.generate_points(line, src, self.mantieni_scala, self.mantieni_rotazione)
        self.report({"INFO"}, f"{len(pts)} punti aggiornati")
        return {"FINISHED"}


class SICIM_OT_inserisci(bpy.types.Operator):
    bl_idname = "sicim_linea.inserisci"
    bl_label = "Inserisci punto dopo"
    bl_description = ("Aggiunge un punto subito dopo quello attivo, a meta' del tratto verso il successivo "
                      "(sull'ultimo punto allunga la linea). Rinumera tutto da solo")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return core.line_of_point(context.active_object, context.scene) is not None

    def execute(self, context):
        ob = context.active_object
        line = core.line_of_point(ob, context.scene)
        e = core.insert_after(line, ob)
        ob.select_set(False)
        e.select_set(True)
        context.view_layer.objects.active = e
        return {"FINISHED"}


class SICIM_OT_rimuovi(bpy.types.Operator):
    bl_idname = "sicim_linea.rimuovi"
    bl_label = "Rimuovi punti selezionati"
    bl_description = "Elimina i punti selezionati della linea e rinumera i restanti. Ne servono almeno 2"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return core.line_of_point(context.active_object, context.scene) is not None

    def execute(self, context):
        line = core.line_of_point(context.active_object, context.scene)
        sel = [o for o in context.selected_objects if o in core.points(line)]
        if not core.remove_points(line, sel):
            self.report({"WARNING"}, "Una linea deve avere almeno 2 punti")
            return {"CANCELLED"}
        pts = core.points(line)
        if pts:
            pts[0].select_set(True)
            context.view_layer.objects.active = line
        return {"FINISHED"}


class SICIM_OT_ruota(bpy.types.Operator):
    bl_idname = "sicim_linea.ruota"
    bl_label = "Torci"
    bl_description = "Ruota i punti selezionati attorno alla direzione di marcia (asse Z dell'empty, la freccia): torce il nastro in quel punto"
    bl_options = {"REGISTER", "UNDO"}

    angolo: FloatProperty(name="Angolo", subtype="ANGLE", default=math.radians(15))

    @classmethod
    def poll(cls, context):
        return core.line_of_point(context.active_object, context.scene) is not None

    def execute(self, context):
        for ob in context.selected_objects:
            if ob.type == "EMPTY" and ob.sicim_linea.is_punto:
                ob.matrix_world = ob.matrix_world @ Matrix.Rotation(self.angolo, 4, "Z")
        return {"FINISHED"}


class SICIM_OT_seleziona_punti(bpy.types.Operator):
    bl_idname = "sicim_linea.seleziona_punti"
    bl_label = "Seleziona tutti i punti"
    bl_description = "Seleziona tutti gli empty della linea attiva, per spostarla o animarla in blocco"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        line = _line_or_report(self, context)
        if not line:
            return {"CANCELLED"}
        pts = core.points(line)
        for ob in context.selected_objects:
            ob.select_set(False)
        for p in pts:
            p.hide_set(False)
            p.select_set(True)
        if pts:
            context.view_layer.objects.active = pts[0]
        return {"FINISHED"}


class SICIM_OT_mostra_punti(bpy.types.Operator):
    bl_idname = "sicim_linea.mostra_punti"
    bl_label = "Mostra / nascondi punti"
    bl_description = "Mostra o nasconde gli empty della linea attiva nella viewport (la linea resta visibile)"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        line = _line_or_report(self, context)
        if not line:
            return {"CANCELLED"}
        pts = core.points(line)
        hide = not all(p.hide_get() for p in pts)
        for p in pts:
            p.hide_set(hide)
        if hide:
            context.view_layer.objects.active = line
        return {"FINISHED"}


class SICIM_OT_seleziona_linea(bpy.types.Operator):
    bl_idname = "sicim_linea.seleziona_linea"
    bl_label = "Seleziona linea"
    bl_description = "Rende attiva questa linea per modificarne le impostazioni"
    bl_options = {"REGISTER", "UNDO"}

    nome: StringProperty()

    def execute(self, context):
        line = bpy.data.objects.get(self.nome)
        if not core.is_line(line):
            return {"CANCELLED"}
        for ob in context.selected_objects:
            ob.select_set(False)
        line.hide_set(False)
        line.select_set(True)
        context.view_layer.objects.active = line
        return {"FINISHED"}


class SICIM_OT_elimina_linea(bpy.types.Operator):
    bl_idname = "sicim_linea.elimina"
    bl_label = "Elimina linea"
    bl_description = "Elimina la linea attiva con tutti i suoi punti e il suo node group. La curva sorgente non viene toccata"
    bl_options = {"REGISTER", "UNDO"}

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        line = _line_or_report(self, context)
        if not line:
            return {"CANCELLED"}
        core.delete_line(line)
        return {"FINISHED"}


class SICIM_OT_preset_velocita(bpy.types.Operator):
    bl_idname = "sicim_linea.preset_velocita"
    bl_label = "Preset velocita'"
    bl_description = "Sostituisce la curva di velocita' con un andamento predefinito"
    bl_options = {"REGISTER", "UNDO"}

    preset: EnumProperty(items=[
        ("LINEARE", "Lineare", "Velocita' costante dall'inizio alla fine"),
        ("EASE", "Ease in-out", "Parte piano, accelera, rallenta alla fine"),
        ("VELOCE_LENTO", "Veloce -> lento", "Scatta subito e rallenta dolcemente verso la fine"),
        ("LENTO_VELOCE", "Lento -> veloce", "Parte piano e accelera verso la fine"),
    ])

    def execute(self, context):
        line = _line_or_report(self, context)
        if not line:
            return {"CANCELLED"}
        fc = nodes.curve_node(core.line_group(line))
        nodes.set_curve_points(fc, core.SPEED_PRESETS[self.preset])
        line.update_tag()
        return {"FINISHED"}


class SICIM_OT_aggiorna_nodi(bpy.types.Operator):
    bl_idname = "sicim_linea.aggiorna_nodi"
    bl_label = "Aggiorna nodi"
    bl_description = ("Ricostruisce il node group della linea con la versione di questo addon, "
                      "conservando parametri, materiali e curva di velocita'. Utile dopo un aggiornamento dell'addon")
    bl_options = {"REGISTER", "UNDO"}

    tutte: BoolProperty(name="Tutte le linee", default=False, description="Aggiorna tutte le linee della scena")

    def execute(self, context):
        lines = core.all_lines(context.scene) if self.tutte else [core.active_line(context)]
        lines = [l for l in lines if l]
        for line in lines:
            ng = core.line_group(line)
            ver = ng.get("sicim_nodes_version", 1)
            if ver < 2:
                core.migrate_points_v2(line)
            if ver < 3:
                core.migrate_points_v3(line)
            nodes.rebuild_keep(ng)
            core.align_line(line, force=True)
            line.update_tag()
        self.report({"INFO"}, f"Aggiornate {len(lines)} linee")
        return {"FINISHED"}


classes = (
    SICIM_OT_nuova_linea, SICIM_OT_curva_parametrica, SICIM_OT_ripristina, SICIM_OT_rigenera, SICIM_OT_inserisci, SICIM_OT_rimuovi, SICIM_OT_ruota,
    SICIM_OT_seleziona_punti, SICIM_OT_mostra_punti, SICIM_OT_seleziona_linea, SICIM_OT_elimina_linea,
    SICIM_OT_preset_velocita, SICIM_OT_aggiorna_nodi,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
