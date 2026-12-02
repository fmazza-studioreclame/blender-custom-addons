# SPDX-License-Identifier: GPL-3.0-or-later
import math

import bpy

from . import core, nodes, shapes


class _Base:
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "SICIM Linea"


class SICIM_PT_main(_Base, bpy.types.Panel):
    bl_label = "SICIM Linea"

    def draw(self, context):
        lay = self.layout
        lines = core.all_lines(context.scene)
        active = core.active_line(context)

        col = lay.column(align=True)
        col.operator("sicim_linea.nuova", icon="ADD")
        col.operator("sicim_linea.curva_parametrica", icon="CURVE_BEZCURVE", text="Nuova da forma (spirale, onda, ellisse)")
        if shapes.is_parametric(context.active_object):
            box = lay.box()
            box.label(text=f"Forma: {context.active_object.name}", icon="CURVE_BEZCURVE")
            context.active_object.sicim_forma.draw(box)
        if not (context.active_object and context.active_object.type == "CURVE"):
            col.label(text="Seleziona una curva per creare una linea", icon="INFO")

        if lines:
            box = lay.box()
            box.label(text="Linee nella scena", icon="OUTLINER_OB_CURVE")
            for line in lines:
                row = box.row(align=True)
                op = row.operator("sicim_linea.seleziona_linea", text=line.name,
                                  icon="RADIOBUT_ON" if line == active else "RADIOBUT_OFF",
                                  depress=(line == active))
                op.nome = line.name
                row.label(text=f"{len(core.points(line))} punti")


class SICIM_PT_percorso(_Base, bpy.types.Panel):
    bl_label = "Percorso"
    bl_parent_id = "SICIM_PT_main"

    @classmethod
    def poll(cls, context):
        return core.active_line(context) is not None

    def draw(self, context):
        lay = self.layout
        line = core.active_line(context)
        lay.label(text=line.name, icon="OUTLINER_OB_MESH")
        lay.prop(line.sicim_linea, "sorgente")
        src = line.sicim_linea.sorgente
        if core.is_bound(line):
            box = lay.box()
            box.label(text="Vincolata alla forma: i punti si torcono soltanto", icon="LOCKED")
            src.sicim_forma.draw(box)
            box.operator("sicim_linea.svincola", icon="UNLOCKED")
        else:
            if shapes.is_parametric(src):
                lay.operator("sicim_linea.vincola", icon="LOCKED")
            lay.operator("sicim_linea.rigenera", icon="FILE_REFRESH")
        row = lay.row(align=True)
        row.operator("sicim_linea.seleziona_punti", icon="RESTRICT_SELECT_OFF", text="Seleziona punti")
        row.operator("sicim_linea.mostra_punti", icon="HIDE_OFF", text="Mostra/nascondi")
        lay.prop(context.scene.sicim_linea, "mostra_numeri")
        lay.prop(context.scene.sicim_linea, "allinea")


class SICIM_PT_punto(_Base, bpy.types.Panel):
    bl_label = "Punto selezionato"
    bl_parent_id = "SICIM_PT_main"

    @classmethod
    def poll(cls, context):
        return core.line_of_point(context.active_object, context.scene) is not None

    def draw(self, context):
        lay = self.layout
        ob = context.active_object
        lay.label(text=ob.name, icon="EMPTY_ARROWS")
        col = lay.column(align=True)
        col.prop(ob.sicim_linea, "larghezza")
        col.prop(ob.sicim_linea, "tensione")
        line = core.line_of_point(ob, context.scene)
        bound = core.is_bound(line)
        if bound:
            lay.label(text="Posizione dalla forma: solo torsione", icon="LOCKED")
        else:
            lay.prop(ob.sicim_linea, "direzione_libera", icon="ORIENTATION_GIMBAL")
            if ob.sicim_linea.direzione_libera:
                lay.label(text="Ruota l'empty: la freccia (Z) e' la direzione", icon="INFO")
        lay.label(text="Torsione (attorno alla direzione di marcia)")
        row = lay.row(align=True)
        for deg in (-90, -15, 15, 90):
            op = row.operator("sicim_linea.ruota", text=f"{deg:+d}°")
            op.angolo = math.radians(deg)
        if not bound:
            row = lay.row(align=True)
            row.operator("sicim_linea.inserisci", icon="ADD", text="Inserisci dopo")
            row.operator("sicim_linea.rimuovi", icon="REMOVE", text="Rimuovi")
        if bound:
            lay.operator("sicim_linea.ripristina", icon="LOOP_BACK", text="Azzera torsione")
        else:
            lay.operator("sicim_linea.ripristina", icon="LOOP_BACK")
        lay.label(text="R Z Z torce il nastro" if bound else "G sposta, R Z Z torce: la linea segue", icon="INFO")


class SICIM_PT_forma(_Base, bpy.types.Panel):
    bl_label = "Forma"
    bl_parent_id = "SICIM_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return core.active_line(context) is not None

    def draw(self, context):
        lay = self.layout
        line = core.active_line(context)
        p = line.sicim_linea
        col = lay.column(align=True)
        col.prop(p, "mid")
        col.prop(p, "outer")
        col.prop(p, "spessore")
        lay.prop(p, "centrale")
        lay.prop(p, "liscia")
        ng = core.line_group(line)
        for key, text in (("PAR_mat_esterno", "Materiale fasce esterne"), ("PAR_mat_interno", "Materiale fascia centrale")):
            nd = ng.nodes.get(key)
            if nd:
                lay.prop(nd.inputs["Material"], "default_value", text=text)


class SICIM_PT_animazione(_Base, bpy.types.Panel):
    bl_label = "Animazione scorrimento"
    bl_parent_id = "SICIM_PT_main"

    @classmethod
    def poll(cls, context):
        return core.active_line(context) is not None

    def draw(self, context):
        lay = self.layout
        line = core.active_line(context)
        p = line.sicim_linea
        lay.prop(p, "modo", text="")
        mode = int(p.modo)
        if mode == 3:
            col = lay.column(align=True)
            col.prop(p, "start")
            col.prop(p, "end")
            lay.label(text="Puoi animare Start/End dal node group", icon="INFO")
            return
        col = lay.column(align=True)
        col.prop(p, "inizio")
        col.prop(p, "durata")
        fps = context.scene.render.fps / context.scene.render.fps_base
        col.label(text=f"= {p.durata / fps:.2f} s, fine al fotogramma {int(p.inizio + p.durata)}")
        if mode == 1:
            lay.prop(p, "scia")

        box = lay.box()
        box.label(text="Velocita' nel tempo", icon="FCURVE")
        box.label(text="X = tempo, Y = avanzamento sul tracciato")
        fc = nodes.curve_node(core.line_group(line))
        if fc:
            box.template_curve_mapping(fc, "mapping")
        row = box.row(align=True)
        for key, text in (("LINEARE", "Lineare"), ("EASE", "Ease"), ("VELOCE_LENTO", "Veloce>lento"), ("LENTO_VELOCE", "Lento>veloce")):
            row.operator("sicim_linea.preset_velocita", text=text).preset = key


class SICIM_PT_estremi(_Base, bpy.types.Panel):
    bl_label = "Empty inizio / fine"
    bl_parent_id = "SICIM_PT_main"

    @classmethod
    def poll(cls, context):
        return core.active_line(context) is not None

    def draw(self, context):
        lay = self.layout
        line = core.active_line(context)
        ends = core.end_empties(line)
        if len(ends) < len(nodes.END_VERTS):
            if core.line_group(line).get("sicim_nodes_version", 1) < nodes.NODES_VERSION:
                lay.label(text="Linea creata con una versione precedente:", icon="INFO")
                lay.operator("sicim_linea.aggiorna_nodi", icon="NODETREE")
            else:
                lay.operator("sicim_linea.estremi", icon="MESH_UVSPHERE")
            return
        col = lay.column(align=True)
        for lab, e in sorted(ends.items(), key=lambda it: list(nodes.END_VERTS).index(it[0])):
            row = col.row(align=True)
            row.operator("sicim_linea.seleziona_estremo", text=f"{lab}: {e.name}", icon="MESH_UVSPHERE",
                         depress=(e == context.active_object)).estremo = lab
        lay.label(text="Seguono il nastro mentre scorre: Z = direzione di marcia.", icon="INFO")
        lay.label(text="Imparenta qui un oggetto o un emettitore di particelle.")


class SICIM_PT_avanzate(_Base, bpy.types.Panel):
    bl_label = "Avanzate"
    bl_parent_id = "SICIM_PT_main"
    bl_options = {"DEFAULT_CLOSED"}

    @classmethod
    def poll(cls, context):
        return core.active_line(context) is not None

    def draw(self, context):
        lay = self.layout
        lay.operator("sicim_linea.aggiorna_nodi", icon="NODETREE").tutte = False
        lay.operator("sicim_linea.aggiorna_nodi", text="Aggiorna nodi di tutte le linee", icon="NODETREE").tutte = True
        lay.separator()
        lay.operator("sicim_linea.elimina", icon="TRASH")


classes = (SICIM_PT_main, SICIM_PT_percorso, SICIM_PT_punto, SICIM_PT_forma, SICIM_PT_animazione, SICIM_PT_estremi, SICIM_PT_avanzate)


def register():
    for c in classes:
        bpy.utils.register_class(c)


def unregister():
    for c in reversed(classes):
        bpy.utils.unregister_class(c)
