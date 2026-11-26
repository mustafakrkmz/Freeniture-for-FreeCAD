"""Bound parts ("bağlı parça", stage BP1): rectangular boards sized and placed by the faces around them.

``spec`` the specification (faces, gaps, thickness, placing and copies, panel model), ``panel_models`` the panel
models, ``geometry`` frames, faces and linear expressions, ``scene`` the faces of a project, ``solver`` the boards
in dependency order with orphans and refused cycles. Pure Python: no FreeCAD, no Qt.
"""
