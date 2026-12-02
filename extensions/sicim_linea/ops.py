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
    bl_label = "Nuova da forma"
    bl_description = ("Crea un percorso da una forma geometrica (spirale, sinusoide, ellisse) nel cursore 3D. "
                      "Mentre regoli i parametri la curva si vede gia' nella viewport, e restano modificabili "
                      "anche dopo dal pannello Forma parametrica")
    bl_options = {"UNDO"}

    tipo: EnumProperty(name="Forma", items=[
        ("SPIRALE", "Spirale", "", "FORCE_VORTEX", 0),
        ("SINUSOIDE", "Sinusoide", "", "IPO_SINE", 1),
        ("ELLISSE", "Cerchio / ellisse", "", "MESH_CIRCLE", 2),
    ], options={"SKIP_SAVE"})
    crea_linea: BoolProperty(
        name="Crea subito la linea", default=True,
        description=("Dopo la curva crea anche la linea SICIM, vincolata alla forma: "
                     "gli empty seguono i parametri e si possono solo torcere finche' non premi Svincola"),
    )
    curva: StringProperty(options={"HIDDEN", "SKIP_SAVE"})

    def _curve(self):
        return bpy.data.objects.get(self.curva) if self.curva else None

    def _create(self, context):
        ob = shapes.make_curve(context, shapes.NAMES[self.tipo], context.scene.cursor.location.copy())
        last = context.window_manager.get("sicim_forma_ultima")
        if last:  # riparte dagli ultimi parametri usati
            for k, v in last.items():
                if k != "attiva":
                    try:
                        setattr(ob.sicim_forma, k, v)
                    except (AttributeError, TypeError):
                        pass
        if self.tipo:
            ob.sicim_forma.tipo = self.tipo
        shapes.rebuild(ob)
        for o in context.selected_objects:
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        self.curva = ob.name
        return ob

    def draw(self, context):
        ob = self._curve()
        if ob is None:
            return
        ob.sicim_forma.draw(self.layout)
        self.layout.prop(self, "crea_linea")

    def invoke(self, context, event):
        self._create(context)
        return context.window_manager.invoke_props_dialog(self, width=320, title="Nuova da forma", confirm_text="Crea")

    def cancel(self, context):
        ob = self._curve()
        if ob is not None:
            cd = ob.data
            bpy.data.objects.remove(ob, do_unlink=True)
            if cd.users == 0:
                bpy.data.curves.remove(cd)

    def execute(self, context):
        ob = self._curve() or self._create(context)
        f = ob.sicim_forma
        context.window_manager["sicim_forma_ultima"] = {k: getattr(f, k) for k in f.bl_rna.properties.keys()
                                                       if k not in ("rna_type", "name", "attiva")}
        new = shapes.NAMES[f.tipo]
        if not ob.name.startswith(new):
            ob.name = new
            ob.data.name = new
        if self.crea_linea:
            context.view_layer.update()
            line = core.create_line(context, ob)
            ob.select_set(False)
            line.select_set(True)
            context.view_layer.objects.active = line
        return {"FINISHED"}


class SICIM_OT_svincola(bpy.types.Operator):
    bl_idname = "sicim_linea.svincola"
    bl_label = "Svincola dalla forma"
    bl_description = ("Stacca la linea dalla forma parametrica: gli empty tornano liberi di essere spostati e ruotati, "
                      "e cambiare i parametri della forma non li muove piu'")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        line = core.active_line(context)
        return line is not None and core.is_bound(line)

    def execute(self, context):
        core.unbind(core.active_line(context))
        return {"FINISHED"}


class SICIM_OT_vincola(bpy.types.Operator):
    bl_idname = "sicim_linea.vincola"
    bl_label = "Vincola alla forma"
    bl_description = ("Rimette i punti sulla forma parametrica e li blocca di nuovo: la posizione torna quella della forma "
                      "(gli spostamenti fatti a mano si perdono), la torsione dei punti resta")
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        line = core.active_line(context)
        return line is not None and not core.is_bound(line) and shapes.is_parametric(line.sicim_linea.sorgente)

    def execute(self, context):
        core.bind(core.active_line(context))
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
        line = core.line_of_point(context.active_object, context.scene)
        if line is not None and core.is_bound(line):
            cls.poll_message_set("La linea e' vincolata alla forma: cambia i punti dai parametri o premi Svincola")
            return False
        return line is not None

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
        line = core.line_of_point(context.active_object, context.scene)
        if line is not None and core.is_bound(line):
            cls.poll_message_set("La linea e' vincolata alla forma: cambia i punti dai parametri o premi Svincola")
            return False
        return line is not None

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


class SICIM_OT_estremi(bpy.types.Operator):
    bl_idname = "sicim_linea.estremi"
    bl_label = "Crea empty inizio / fine"
    bl_description = ("Crea gli empty <linea>_Inizio e <linea>_Fine, che seguono l'inizio e la fine del nastro mentre scorre. "
                      "Usali per imparentare un oggetto o un emettitore di particelle (scia). Se esistono gia', li ricollega")
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        line = _line_or_report(self, context)
        if not line:
            return {"CANCELLED"}
        ng = core.line_group(line)
        if ng.get("sicim_nodes_version", 1) < nodes.NODES_VERSION:
            self.report({"ERROR"}, "Premi prima Avanzate > Aggiorna nodi")
            return {"CANCELLED"}
        core.ensure_end_empties(line)
        return {"FINISHED"}


class SICIM_OT_seleziona_estremo(bpy.types.Operator):
    bl_idname = "sicim_linea.seleziona_estremo"
    bl_label = "Seleziona empty"
    bl_description = "Seleziona l'empty che segue questa estremita' del nastro"
    bl_options = {"REGISTER", "UNDO"}

    estremo: StringProperty()

    def execute(self, context):
        line = _line_or_report(self, context)
        e = core.end_empties(line).get(self.estremo) if line else None
        if e is None:
            return {"CANCELLED"}
        for ob in context.selected_objects:
            ob.select_set(False)
        e.hide_set(False)
        e.select_set(True)
        context.view_layer.objects.active = e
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
            core.ensure_end_empties(line)
            core.align_line(line, force=True)
            line.update_tag()
        self.report({"INFO"}, f"Aggiornate {len(lines)} linee")
        return {"FINISHED"}


classes = (
    SICIM_OT_nuova_linea, SICIM_OT_curva_parametrica, SICIM_OT_svincola, SICIM_OT_vincola, SICIM_OT_ripristina, SICIM_OT_rigenera, SICIM_OT_inserisci, SICIM_OT_rimuovi, SICIM_OT_ruota,
    SICIM_OT_seleziona_punti, SICIM_OT_mostra_punti, SICIM_OT_seleziona_linea, SICIM_OT_elimina_linea,
    SICIM_OT_preset_velocita, SICIM_OT_aggiorna_nodi, SICIM_OT_estremi, SICIM_OT_seleziona_estremo,
)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
