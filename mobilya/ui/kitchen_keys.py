"""Stage K strings kept in tables and translated when shown (for the catalog completeness test)."""


def kitchen_keys() -> set[str]:
    from mobilya.cad import kitchen as cad_kitchen, room as cad_room
    from mobilya.domain import appliances, cabinet, room
    from mobilya.services import kitchen
    keys = set(cad_room.TRANSACTIONS) | set(cad_kitchen.TRANSACTIONS)
    keys |= set(appliances.KIND_NAMES.values()) | set(appliances.MOUNT_NAMES.values())
    keys |= {a.name for a in appliances.DEFAULT_APPLIANCES}
    keys |= set(room.SHAPE_NAMES.values()) | set(room.OPENING_NAMES.values()) | set(room.SHAPE_HINTS.values())
    keys |= set(cabinet.UNIT_NAMES.values()) | set(cabinet.NICHE_FRONT_NAMES.values())
    keys |= set(kitchen.VARIANT_NAMES.values()) | set(kitchen.UNIT_NAMES.values())
    keys |= set(kitchen.TEMPLATE_NAMES.values()) | set(kitchen.TEMPLATE_DESCRIPTIONS.values())
    keys |= set(kitchen.HOST_WORDS.values())                  # November 2026: an appliance into a cabinet
    try:
        from mobilya.ui import cabinet_form, kitchen_icons, kitchen_panel, room_drawings
        keys |= kitchen_panel.table_keys() | set(cabinet_form.NICHE_FRONT_TEXTS.values())
        keys |= set(kitchen_icons.SHORT.values())
        keys |= set(room_drawings.MARKER_LETTER.values())
    except ImportError:  # pragma: no cover - the panel needs Qt
        pass
    return keys
