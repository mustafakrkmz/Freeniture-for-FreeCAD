"""Stage BP1 (and BP2) strings kept in tables and translated when shown (for the catalog completeness test)."""


def bound_keys() -> set[str]:
    from mobilya.cad import bound as cad_bound
    from mobilya.domain.bound import scene
    from mobilya.services import bound
    keys = set(cad_bound.TRANSACTIONS) | set(bound.STATE_NAMES.values())
    for table in (scene.EDGE_WORDS, scene.FACE_WORDS, scene.CAVITY_WORDS, scene.WALL_WORDS):
        keys |= set(table.values())
    keys |= {scene.INNER, scene.OUTER}
    from mobilya.domain.bound import pick     # stage BP2
    for table in (pick.KIND_NAMES, pick.DIRECTION_WORDS, pick.SLOT_WORDS):
        keys |= set(table.values())
    from mobilya.domain.bound import joints, rules      # stage BP3: joint rules, sets and what a face got
    keys |= set(rules.KIND_NAMES.values()) | set(rules.PLACING_NAMES.values()) | {s.name for s in rules.DEFAULT_SETS}
    keys |= set(joints.STATE_NAMES.values()) | set(joints.END_WORDS.values())
    from mobilya.domain.bound import outline            # stage BP4: the shapes of the boards between faces at an angle
    keys |= set(outline.KIND_NAMES.values())
    try:
        from mobilya.ui import bound_shape
        keys |= {text for _, text in bound_shape.CORNER_TEXTS} | {bound_shape.HELP}
    except ImportError:  # pragma: no cover - the panel needs Qt
        pass
    try:
        from mobilya.ui import bound_joints as joint_panel
        keys |= set(joint_panel.SHORT.values()) | {joint_panel.HELP}
    except ImportError:  # pragma: no cover - the panel needs Qt
        pass
    try:
        from mobilya.ui import bound_panel
        for table in (bound_panel.PLACINGS, bound_panel.REPEATS, bound_panel.ALIGN_TEXTS, bound_panel.SENSE_TEXTS,
                      bound_panel.GRAIN_TEXTS, bound_panel.REFERENCE_TEXTS):
            keys |= {text for _, text in table}
        keys.add(bound_panel.HELP)
        from mobilya.ui import bound_click        # stage BP2: the click flow
        for table in (bound_click.KIND_TEXTS, bound_click.PLACE_TEXTS, bound_click.ALIGN_SHORT):
            keys |= {text for _, text in table}
        for table in (bound_click.KIND_TIPS, bound_click.CREATE_TEXTS, bound_click.PLACE_TIPS, bound_click.ALIGN_LONG):
            keys |= set(table.values())
        keys |= {bound_click.TITLE, bound_click.HINT, bound_click.PART_NOTE}
        keys |= set(bound_click.LEADS.values()) | set(bound_click.AGAINST_TEXTS.values())    # November 2026
        keys |= set(bound_click.BACK_TEXTS.values()) | set(bound_click.BACK_TIPS.values())
        keys |= set(bound_click.VOLUME_NAMES.values()) | {bound_click.FIT_TEXT, bound_click.FIT_TIP}
        from mobilya.domain.bound import backs
        keys |= set(backs.TYPE_NAMES.values())
        from mobilya.ui import bound_faces
        keys |= {bound_faces.TITLE, bound_faces.HINT} | set(bound_faces.AGAINST_WORDS.values())
    except ImportError:  # pragma: no cover - the panel needs Qt
        pass
    return keys
