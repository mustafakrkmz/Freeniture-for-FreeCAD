"""The exploded view's settings in the FreeCAD document: one text property on the cabinet (``ExplodeSettings``).

Changing them is one transaction (one Undo step) and touches nothing else: the parts, their expressions, holes and
fittings stay as they are. The view itself is drawn outside the document (``mobilya.ui.exploded_view``) and in the
PDF; a file opens without Freeniture (the property is plain text).
"""
from typing import Any

from mobilya.services.exploded import ExplodeSettings
from .document_ops import document, transaction

PROPERTY = "ExplodeSettings"
TRANSACTION = "Exploded view settings"
TRANSACTIONS = (TRANSACTION,)


def stored(root: Any) -> str:
    """The cabinet's settings text ("" = the automatic view)."""
    return str(getattr(root, PROPERTY, "") or "")


def set_settings(document_name: str, name: str, settings: Any) -> dict[str, str]:
    """Store a cabinet's exploded view settings (a JSON text or object; checked first); one Undo step."""
    from .cabinets import _root
    text = ExplodeSettings.from_json(settings).text()
    doc = document(document_name)
    root = _root(doc, name)
    if stored(root) == text:
        return {"document": doc.Name, "name": root.Name}
    with transaction(doc, TRANSACTION):
        if PROPERTY not in root.PropertiesList:
            root.addProperty("App::PropertyString", PROPERTY, "Cabinet",
                             "Freeniture exploded view: how far the parts are pulled apart, parts moved their own way")
        setattr(root, PROPERTY, text)
    return {"document": doc.Name, "name": root.Name}
