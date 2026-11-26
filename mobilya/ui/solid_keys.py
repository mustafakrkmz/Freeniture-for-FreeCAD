"""Translatable strings of the solid-wood modules kept in tables (stage D), for the catalog test."""


def solid_keys() -> set[str]:
    from mobilya.cad.solid.pieces import TRANSACTIONS
    from mobilya.domain.solid import joints, model, presets, stock
    from mobilya.ui.solid_form import solid_form_keys
    keys = set(TRANSACTIONS) | set(joints.JOINT_NAMES.values()) | set(stock.SHAPE_NOTES.values())
    keys |= set(joints.TENON_STYLE_NAMES.values()) | set(joints.THROUGH_STYLE_NAMES.values())     # stage D+
    keys |= set(model.EXTRA_NAMES.values())
    keys |= set(stock.FAMILY_NAMES.values()) | set(stock.LEG_PAIRS.values()) | set(stock.SIDE_PAIRS.values())  # quality
    from mobilya.domain.solid import trestle
    keys |= trestle.trestle_keys()
    for table in (model.KIND_NAMES, model.LEG_SHAPE_NAMES, model.STRETCHER_NAMES, model.FIXING_NAMES,
                  model.BACK_STYLE_NAMES, model.GROUP_NAMES, model.LEG_NAMES, model.APRON_NAMES,
                  model.STRETCHER_PART_NAMES, model.SHELF_RAIL_NAMES, model.PLANK_NAMES):
        keys |= set(table.values())
    keys |= {p.name for p in presets.SOLID_PRESETS} | {p.description for p in presets.SOLID_PRESETS}
    from mobilya.domain.solid import exceptions
    keys |= {text for _, text in exceptions.COUNTED_NAMES}     # stage D+
    try:
        from mobilya.domain.solid import chair
        keys |= chair.chair_keys()
    except ImportError:  # pragma: no cover - chairs not built yet
        pass
    return keys | solid_form_keys()
