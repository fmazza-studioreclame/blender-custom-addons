# SPDX-License-Identifier: GPL-3.0-or-later
"""SICIM Linea 3D: nastro a tre fasce guidato da empty, con animazione di scorrimento.

Pannello: Viewport 3D > Sidebar (N) > SICIM Linea.
"""

import bpy

from . import core, ops, props, ui

_modules = (props, ops, ui)


def register():
    for m in _modules:
        m.register()
    bpy.app.handlers.depsgraph_update_post.append(core.on_depsgraph_update)
    bpy.app.handlers.load_post.append(core.on_load)


def unregister():
    for lst, fn in ((bpy.app.handlers.depsgraph_update_post, core.on_depsgraph_update),
                    (bpy.app.handlers.load_post, core.on_load)):
        for h in [h for h in lst if getattr(h, "__name__", "") == fn.__name__ and getattr(h, "__module__", "") == fn.__module__]:
            lst.remove(h)
    for m in reversed(_modules):
        m.unregister()
