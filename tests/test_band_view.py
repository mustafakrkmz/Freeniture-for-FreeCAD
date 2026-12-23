"""December 2026, "Show edge bands": which band gets which colour and what the key says (the view itself:
``test_band_view_integration``)."""
from mobilya.services.edge_bands import EdgeBand
from mobilya.ui import band_view

BANDS = [EdgeBand("EB1", "Beyaz", thickness=0.8, default=True), EdgeBand("EB2", "Beyaz", thickness=2.0, default=True),
         EdgeBand("EB3", "Antrasit", "#3c3f44", 2.0)]


def test_every_band_has_its_own_colour_and_the_key_counts_its_edges():
    rows = band_view.legend({(2.0, "EB3"): 4, (0.8, "EB1"): 9, (2.0, "EB2"): 8}, BANDS)
    assert [colour for colour, *_ in rows] == [colour for _, colour in band_view.COLOURS[:3]]      # thinnest first
    assert "9" in rows[0][2] and "Antrasit" in rows[2][2]
    assert band_view.band_name((1.0, ""), BANDS).startswith("PVC 1")          # a thickness no band of the list has


def test_the_button_is_on_the_view_toolbar_and_in_the_menu():
    from mobilya.ui import commands
    command = next(c for c in commands.COMMANDS if c.name == band_view.COMMAND)
    assert command.checkable and command.accel == "X, B"
    assert command.name in dict(commands.TOOLBARS)["View"] and command.name in dict(commands.MENUS)[("View",)]
