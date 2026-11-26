"""Materials by what is said and by their decor: "sağ dikmeyi meşe rengi suntalam yap" finds the part and the
material; the render takes a material's decor photo, else its colour (a wood's grain dyed to it), else its name."""
import pytest

from mobilya import api
from mobilya.domain import render as model
from mobilya.services import part_words
from mobilya.services.board_materials import BoardMaterial
from mobilya.settings import Settings
from tests.api_fakes import ApiCad

PARTS = [("left", "Left side", "Sol yan"), ("right", "Right side", "Sağ yan"), ("top", "Top", "Üst"),
         ("back", "Back", "Arkalık"), ("shelf_01", "Shelf 1", "Raf 1"), ("shelf_02", "Shelf 2", "Raf 2"),
         ("door_1", "Door 1", "Kapak 1"), ("door_2", "Door 2", "Kapak 2")]
LIBRARY = [BoardMaterial("Suntalam", "Suntalam"), BoardMaterial("Suntalam Meşe", "Suntalam", "Meşe", "#b8915f",
                                                                grain=True),
           BoardMaterial("Suntalam Ceviz", "Suntalam", "Ceviz", "#6e4a2f", grain=True),
           BoardMaterial("MDF Lake Antrasit", "MDF Lake", "Antrasit", "#3f4347")]


@pytest.mark.parametrize("said, roles, field", [
    ("sağ dikmeyi", ("right",), ""), ("2. rafı", ("shelf_02",), ""), ("rafları", ("shelf_01", "shelf_02"), ""),
    ("sol kapağı", ("door_1",), ""), ("kapakları", (), "front_material"), ("arkalığı", (), "back_material"),
    ("dolabın gövdesini", (), "material")])
def test_the_part_said(said, roles, field):
    target = part_words.part_target(said, PARTS)
    assert (target.roles, target.field) == (roles, field)


def test_the_material_said():
    assert part_words.material_name("meşe rengi suntalam", LIBRARY) == ("Suntalam Meşe", True)
    assert part_words.material_name("ceviz", LIBRARY, "Suntalam") == ("Suntalam Ceviz", True)     # its own type
    assert part_words.material_name("zebrano suntalam", LIBRARY) == ("Suntalam Zebrano", False)
    new = part_words.new_material("Suntalam Zebrano", LIBRARY)
    assert (new.type, new.colour, new.grain) == ("Suntalam", "Zebrano", True)


def test_the_render_takes_the_photo_else_the_colour_else_the_name(tmp_path):
    photo = model.decor_look("Suntalam Sonoma", model.Decor(photo=str(tmp_path / "sonoma.jpg"), size=1800))
    assert photo.texture.endswith("sonoma.jpg") and photo.size == 1800
    walnut = model.decor_look("Suntalam Ceviz", model.Decor("#6e4a2f", grain=True))
    assert walnut.texture == "walnut.jpg" and all(t < 0.6 for t in walnut.tint)        # the grain dyed darker
    lacquer = model.decor_look("MDF Lake Antrasit", model.Decor("#3f4347"))
    assert lacquer.kind == "colour" and lacquer.coat == 1.0 and max(lacquer.colour) < 0.07
    decors = {"suntalam ceviz": model.Decor("#6e4a2f", grain=True)}
    assert model.material_look("Suntalam Ceviz", "board", {}, decors)[0] == "material:Suntalam Ceviz"
    assert model.material_look("Suntalam Ceviz", "board", {"Suntalam Ceviz": "oak"}, decors)[0] == "oak"
    assert model.material_look("Suntalam", "board", {}, decors)[0] == "white"


def test_the_assistant_puts_a_material_on_a_part(tmp_path):
    session = api.Session(ApiCad(), None, Settings(tmp_path / "out", tmp_path / "data"))
    session.execute("project_new", {"label": "Salon", "code": "S1"})
    name = session.execute("cabinet_create", {"preset": "kitchen_base", "label": "Alt 1"})["name"]
    done = session.execute("part_material", {"name": name, "part": "sağ dikmeyi", "material": "meşe rengi suntalam"})
    assert done["parts"] == ["right"] and done["material"] == "Suntalam Meşe"
    materials = {p["role"]: p["material"] for p in session.cabinet(name)["parts"]}
    assert materials["right"] == "Suntalam Meşe" and materials["left"] != "Suntalam Meşe"
    fronts = session.execute("part_material", {"name": name, "part": "kapakları", "material": "zebrano"})
    assert fronts["added_to_library"] and session.cabinet(name)["parameters"]["front_material"].endswith("Zebrano")
    assert any(m["name"].endswith("Zebrano") for m in session.execute("materials_list", {})["materials"])
    picture = tmp_path / "decor.jpg"
    picture.write_bytes(b"\xff\xd8\xff\xe0 not checked here")
    saved = session.execute("material_save", {"material": {"type": "Suntalam", "colour": "Sonoma", "photo":
                                                           str(picture), "size": 1800}})
    assert saved["material"]["photo"] == "Suntalam_Sonoma.jpg"
    assert (tmp_path / "data" / "decors" / "Suntalam_Sonoma.jpg").is_file()
