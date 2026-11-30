# SPDX-License-Identifier: GPL-3.0-or-later
"""SICIM Linea 3D: nastro a tre fasce guidato da empty, con animazione di scorrimento.

Pannello: Viewport 3D > Sidebar (N) > SICIM Linea.
"""

from . import ops, props, ui

_modules = (props, ops, ui)


def register():
    for m in _modules:
        m.register()


def unregister():
    for m in reversed(_modules):
        m.unregister()
