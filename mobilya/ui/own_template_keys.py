"""Stage BP5 strings kept in tables and translated when shown (for the catalog completeness test)."""


def own_template_keys() -> set[str]:
    from mobilya.cad import face_box, own_templates as cad_templates
    from mobilya.domain.bound import scene, templates
    keys = set(face_box.TRANSACTIONS) | set(cad_templates.TRANSACTIONS)
    keys |= set(templates.CATEGORIES.values()) | set(templates.SIZE_LABELS.values())
    keys |= set(templates.FIELD_LABELS.values()) | set(scene.BOX_WORDS.values())
    try:
        from mobilya.ui import own_templates
        keys |= {own_templates.HELP_USE, own_templates.HELP_SAVE}
    except ImportError:  # pragma: no cover - the panel needs Qt
        pass
    return keys
