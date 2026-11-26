"""October 2026: sliding door systems from the makers' documents (mobilya/data/hardware/sliding.json): the door sizes
follow each document's own formula, its fittings' holes and grooves are drilled, what it does not give is said, a
system Freeniture does not build yet is refused with the reason, and the cabinet keeps its own copy."""
import pytest

from mobilya.domain import suppliers
from mobilya.domain.cabinet import Cabinet, from_native
from mobilya.domain.drilling import drilling_plan
from mobilya.domain.sliding import describe

WARDROBE = dict(width=1800, height=2100, depth=620, plinth_height=80, door_count=2, door_system="sliding",
                shelf_count=2)
CLEAR_WIDTH, CLEAR_HEIGHT = 1800 - 36, 2100 - 80 - 36


def _system(key: str):
    return suppliers.shipped("sliding")[key]


def _cabinet(key: str, **change) -> Cabinet:
    maker = _system(key)
    return Cabinet(**{**WARDROBE, "sliding_maker": maker, "sliding_system": maker.carrier, **change})


def test_every_shipped_system_names_its_document():
    systems = suppliers.shipped("sliding")
    assert len(systems) >= 5
    assert all(system.sources and system.sources[0].url.startswith("https://") for system in systems.values())


def test_hawa_combino_by_its_printed_formulas():
    cabinet = _cabinet("hafele_hawa_combino_35_if", front_thickness=19)
    for count in (2, 3):
        leaves = _cabinet("hafele_hawa_combino_35_if", front_thickness=19, door_count=count, width=2400 if count == 3
                          else 1800).door_leaves()
        clear = (2400 if count == 3 else 1800) - 36
        assert round(leaves[0].size[0], 3) == round((clear + (26 if count == 2 else 56)) / count, 3)
    leaf = cabinet.door_leaves()[0]
    assert leaf.size[2] == (2100 - 80) - 74 and leaf.position[0] == 18 + 2       # over the outside; 2 mm at a side
    grooves = [g for g in drilling_plan(cabinet).grooves if g.role.startswith("door_")]
    assert len(grooves) == 2 and all(g.face == "Z-" and g.high[2] - g.low[2] == 10 for g in grooves)


def test_slido_and_slideline_heights_and_holes():
    slido = _cabinet("hafele_slido_classic_40_if_c").door_leaves()[0]
    assert slido.size[2] == CLEAR_HEIGHT - 23.5 and round(slido.size[0], 3) == (CLEAR_WIDTH + 20) / 2
    cabinet = _cabinet("hettich_slideline_m_inset_2")
    leaf = cabinet.door_leaves()[0]
    assert leaf.size[2] == CLEAR_HEIGHT - 27 and leaf.position[2] == 80 + 18 + 12     # on its 12 mm bottom profile
    holes = [h for h in drilling_plan(cabinet).holes if h.purpose == "sliding_fitting" and h.role == "door_1"]
    assert len(holes) == 12 and all(h.face == "Y+" for h in holes)
    assert sorted({round(h.origin[2], 1) for h in holes}) == [11.5, 43.5, 75.5] + sorted(
        round(leaf.size[2] - d, 1) for d in (91, 59, 27))
    tall = _cabinet("hettich_slideline_m_inset_2", height=2300)
    assert "sliding_height" in {i.code for i in drilling_plan(tall).issues}                # over 2000 mm


def test_what_a_document_lacks_is_said_and_generic_values_are_flagged():
    samet = _cabinet("samet_smt_100")
    text = "\n".join(describe(samet))
    assert "Samet SMT 100 brochure" in text                                     # its document is named
    assert _system("samet_smt_100").missing()                                     # its height and holes
    generic = "\n".join(describe(Cabinet(**WARDROBE)))
    assert generic.count("\n") >= 2 and not Cabinet(**WARDROBE).sliding_maker


def test_a_system_mobilya_does_not_build_yet_is_refused_with_the_reason():
    assert _system("hettich_topline_l").buildable
    with pytest.raises(ValueError):
        _cabinet("hettich_topline_l")
    with pytest.raises(ValueError):
        _cabinet("hafele_hawa_combino_35_if", front_thickness=18)                         # 19 mm doors only


def test_the_cabinet_keeps_its_copy():
    cabinet = _cabinet("hettich_slideline_m_inset_2")
    assert from_native(cabinet.native_values()).sliding_maker == cabinet.sliding_maker


def test_the_form_lists_the_systems_and_builds_with_the_chosen_one():
    from mobilya.ui.qt import QApplication
    QApplication.instance() or QApplication([])
    from mobilya.ui.cabinet_form import CabinetForm
    form = CabinetForm(["Suntalam", "MDF", "Laminat Tezgah"])
    form.set_systems([], [], list(suppliers.shipped("sliding").values()))
    form.set_spec(Cabinet(**WARDROBE))
    combo = form.sliding_choice
    keys = [combo.itemData(i) for i in range(combo.count())]
    # November 2026: the list follows the track type (bottom-running here): its generic system first, its makers
    assert keys[0] == "generic:bottom" and "generic:top" not in keys and "hettich_slideline_m_inset_2" in keys
    form.sliding_carrier.setCurrentIndex(form.sliding_carrier.findData("top"))
    tops = [combo.itemData(i) for i in range(combo.count())]
    assert tops[0] == "generic:top" and not combo.model().item(tops.index("hettich_topline_l")).isEnabled()
    form.sliding_carrier.setCurrentIndex(form.sliding_carrier.findData("bottom"))
    keys = [combo.itemData(i) for i in range(combo.count())]
    combo.setCurrentIndex(keys.index("hettich_slideline_m_inset_2"))
    spec = form.spec()
    assert spec.sliding_maker.key == "hettich_slideline_m_inset_2" and spec.sliding_system == "bottom"
    form.set_spec(spec)
    assert form.spec() == spec and "Hettich" in form.sliding_note.text()
