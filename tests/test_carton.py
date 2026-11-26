"""November 2026: the box of a package laid flat (FEFCO 0201, 0202, 0203) and its DXF with the box's barcode and QR
code."""
import pytest

from mobilya.domain import carton
from mobilya.domain.carton import CartonOptions, blank
from mobilya.services.barcodes import code128_modules, qr_matrix
from mobilya.services.carton_dxf import BoxLabel, carton_dxf, label_fits


def _area(points):
    return abs(sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(points, points[1:] + points[:1]))) / 2


def test_a_regular_slotted_box():
    t = 4.0
    item = blank((800, 600, 120), CartonOptions(style="0201", thickness=t, opening="top", glue_flap=35))
    assert item.inside == (800, 600, 120)
    assert (item.panel_length, item.panel_width, item.depth) == (804, 604, 128)
    assert item.flap == pytest.approx(302)                      # the outer flaps meet in the middle
    assert item.size == pytest.approx((35 + 2 * (804 + 604), 2 * 302 + 128))
    outline = list(item.cuts[0])
    assert min(x for x, _ in outline) == 0 and max(x for x, _ in outline) == pytest.approx(item.size[0])
    # The outline is the blank less the slots and the glue flap's cut corners.
    slots = 2 * 3 * item.slot * item.flap
    taper = min(carton.GLUE_TAPER, item.depth / 4)
    full = item.size[0] * item.size[1] - 35 * 2 * item.flap - slots - 35 * taper
    assert _area(outline) == pytest.approx(full)
    vertical = [c for c in item.creases if c[0] == c[2]]
    assert [c[0] for c in vertical] == pytest.approx([35, 35 + 804, 35 + 804 + 604, 35 + 2 * 804 + 604])


def test_the_flaps_of_each_style():
    common = dict(thickness=3.0, opening="top")
    r = blank((800, 600, 120), CartonOptions(style="0201", **common))
    o = blank((800, 600, 120), CartonOptions(style="0202", overlap=60, **common))
    f = blank((800, 600, 120), CartonOptions(style="0203", **common))
    assert o.flap == pytest.approx(r.flap + 30) and f.flap == pytest.approx(2 * r.flap)


def test_least_board_closes_the_smallest_face():
    flat = (2000, 600, 80)
    auto = blank(flat, CartonOptions(opening="auto"))
    top = blank(flat, CartonOptions(opening="top"))
    end = blank(flat, CartonOptions(opening="end"))
    assert auto.area <= min(top.area, end.area) + 1e-9
    assert end.inside == (600, 80, 2000) and top.inside == (2000, 600, 80)
    long = CartonOptions(opening="top", max_blank=2500)
    assert carton.warnings(blank(flat, long), long)              # 5 m of blank: too long for the box maker


def test_wrong_options_are_refused():
    for wrong in (dict(style="0427"), dict(thickness=0.1), dict(glue_flap=5), dict(opening="side")):
        with pytest.raises(ValueError):
            blank((500, 400, 100), CartonOptions(**wrong))


def test_the_dxf_has_cuts_creases_and_the_codes():
    ezdxf = pytest.importorskip("ezdxf")
    from ezdxf import recover
    import io
    item = blank((800, 600, 120), CartonOptions(opening="top"))
    code = carton.box_id("M1", 3)
    text = carton.qr_text("Mutfak Ayşe", code, 3, 5, (800, 600, 120), 24.5, ("Baza 1", "Üst dolap"), 12)
    assert code == "M1-K03" and text.isascii() and "KOLI 3/5" in text and "Ust dolap" in text
    label = BoxLabel(code, text, ("Paket 3/5", "800 x 600 x 120 mm"))
    assert label_fits(item, label) == []
    data = carton_dxf(item, label, ("FEFCO 0201",))
    doc, auditor = recover.read(io.BytesIO(data.encode("ascii")))
    assert not auditor.errors
    msp = doc.modelspace()
    layers = {e.dxf.layer for e in msp}
    assert layers == {"CUT", "CREASE", "PRINT", "NOTE"}
    assert doc.layers.get("CREASE").dxf.linetype == "DASHED"
    solids = [e for e in msp if e.dxftype() == "SOLID"]
    bars = sum(1 for i, dark in enumerate(code128_modules(code)) if dark and (i == 0 or not code128_modules(code)[i - 1]))
    runs = sum(1 for row in qr_matrix(text) for i, dark in enumerate(row) if dark and (i == 0 or not row[i - 1]))
    assert len(solids) == bars + runs
    texts = [e.dxf.text for e in msp if e.dxftype() == "TEXT"]
    assert code in texts and "FEFCO 0201" in texts
    x0, y0, w, h = item.panel(0)                                 # the label on the first long panel
    assert all(x0 <= e.dxf.vtx0[0] and e.dxf.vtx3[0] <= x0 + w and y0 <= e.dxf.vtx0[1] <= y0 + h for e in solids)


def test_a_panel_too_small_for_the_codes():
    item = blank((300, 200, 30), CartonOptions(opening="top"))
    label = BoxLabel("M1-K01", "x" * 150)
    assert "qr" in label_fits(item, label)
    data = carton_dxf(item, label)
    assert "SOLID" in data or "barcode" in label_fits(item, label)
