"""Tests für Massenangaben und Molmassen (NucDB-Atommassen, CIAAW-Atomgewichte)."""

import os

import pytest

from activity_partitioning import Stock, split_equally
from activity_partitioning.chains import ChainError, DecayChain
from activity_partitioning.cli import main as cli
from activity_partitioning.cli_chains import parse_molar_masses
from activity_partitioning.core import PlanError
from activity_partitioning.nuclides import NuclideDB
from activity_partitioning.units import (
    N_A, UnitError, format_mass, format_molar_mass, parse_mass, parse_molar_mass,
    parse_quantity, parse_specific_activity,
)

DAY = 86400.0
YEAR = 365.2422 * DAY


@pytest.fixture(scope="module")
def db():
    return NuclideDB(overlay=False)


@pytest.mark.parametrize("text, grams", [
    ("1 g", 1.0), ("250 µg", 250e-6), ("250 ug", 250e-6), ("3 ng", 3e-9), ("2 kg", 2e3),
    ("5 fg", 5e-15), ("1,5 mg", 1.5e-3),
])
def test_parse_mass(text, grams):
    assert parse_mass(text) == pytest.approx(grams)
    q = parse_quantity(text)
    assert (q.kind, q.per) == ("mass", None) and q.value == pytest.approx(grams)


def test_mass_concentration_and_specific_activity():
    q = parse_quantity("1 mg/mL")
    assert (q.kind, q.per) == ("mass", "volume") and q.value == pytest.approx(1.0)   # g/L
    q = parse_quantity("10 GBq/mg")
    assert (q.kind, q.per) == ("activity", "mass") and q.value == pytest.approx(1e13)  # Bq/g
    # je Masse -> je Stoffmenge über die Molmasse
    assert parse_specific_activity("10 GBq/mg", 30.97) == pytest.approx(1e13 * 30.97)
    assert parse_specific_activity("1,85 TBq/mmol") == pytest.approx(1.85e15)
    with pytest.raises(UnitError, match="Molmasse"):
        parse_specific_activity("10 GBq/mg")


def test_parse_and_format_molar_mass():
    assert parse_molar_mass("238,05 g/mol") == pytest.approx(238.05)
    assert parse_molar_mass("238.05") == pytest.approx(238.05)
    assert parse_molar_mass("238,05 u") == pytest.approx(238.05, rel=1e-8)
    assert parse_molar_mass("0,23805 kg/mol") == pytest.approx(238.05)
    for bad in ("0", "-3 g/mol", "abc", "5 MBq"):
        with pytest.raises(UnitError):
            parse_molar_mass(bad)
    assert format_molar_mass(31.973907) == "31,97391 g/mol"
    assert format_mass(2.5e-6) == "2,5 µg"


def test_molar_mass_from_nucdb(db):
    p32 = db.get("P-32")
    assert p32.molar_mass == pytest.approx(31.97391, rel=1e-6)   # AME2020
    assert "AME" in p32.molar_mass_source or p32.molar_mass_source
    m, origin = db.molar_mass_for("P-32", carrier_free=True)
    assert m == pytest.approx(p32.molar_mass) and "P-32" in origin
    m, origin = db.molar_mass_for("P-32", carrier_free=False)
    assert m == pytest.approx(30.973762, rel=1e-6) and "CIAAW" in origin    # Element P
    # stabile Endglieder haben ebenfalls Atommassen
    assert DecayChain(db, "U-238").molar_mass("Pb-206") == pytest.approx(205.97447, rel=1e-6)


def test_stock_from_mass_carrier_free(db):
    u238 = db.get("U-238")
    stock = Stock.from_quantity(u238, "1 g", molar_mass=u238.molar_mass)
    n = 1 / u238.molar_mass
    assert stock.amount_at(0) == pytest.approx(n)
    assert stock.activity == pytest.approx(u238.decay_constant * n * N_A)
    assert stock.activity == pytest.approx(12.44e3, rel=2e-3)            # 1 g U-238 ≈ 12,4 kBq
    assert stock.mass_at(0) == pytest.approx(1.0)
    with pytest.raises(PlanError, match="Molmasse"):
        Stock.from_quantity(u238, "1 g")


def test_stock_from_mass_carrier_added(db):
    p32 = db.get("P-32")
    m_p = db.molar_mass_for("P-32", carrier_free=False)[0]
    spec = parse_specific_activity("10 GBq/mg", m_p)
    stock = Stock.from_quantity(p32, "50 µg", specific_activity=spec, molar_mass=m_p)
    assert stock.activity == pytest.approx(0.5e9)                         # 50 µg · 10 GBq/mg
    result = split_equally(stock, [0, 7 * DAY, 14 * DAY])
    masses = [w.mass for w in result.withdrawals]
    assert sum(masses) == pytest.approx(50e-6)                             # Träger: Masse konstant
    for w in result.withdrawals:
        assert w.mass == pytest.approx(w.fraction * 50e-6)


def test_chain_mass_input(db):
    chain = DecayChain(db, "U-238")
    atoms = chain.atoms_from("U-238", parse_quantity("1 g"))
    assert atoms == pytest.approx(N_A / chain.molar_mass("U-238"))
    chain.set_molar_masses({"U-238": 238.0})
    assert chain.molar_mass_info("U-238") == (238.0, "eigene Angabe")
    assert chain.atoms_from("U-238", parse_quantity("1 g")) == pytest.approx(N_A / 238.0)
    with pytest.raises(ChainError):
        chain.set_molar_masses({"Cs-137": 137.0})
    with pytest.raises(ChainError):
        chain.set_molar_masses({"U-238": -1.0})
    assert parse_molar_masses(["U-238=238,05 g/mol; Th-234=234"]) == {
        "U-238": pytest.approx(238.05), "Th-234": pytest.approx(234.0)}
    with pytest.raises(ValueError):
        parse_molar_masses(["U-238"])


def test_practically_stable_end(db):
    chain = DecayChain(db, "Np-237")
    assert chain.members[-1] == "Bi-209" and "Bi-209" not in chain.radioactive
    assert "praktisch stabil" in "\n".join(chain.describe())


def test_cli_masses(capsys, tmp_path):
    assert cli(["zerfall", "-n", "U-238", "-m", "1 g", "--nach", "1 a"]) == 0
    out = capsys.readouterr().out
    assert "Molmasse M = 238,0508 g/mol" in out and "12,44 kBq" in out
    assert cli(["zerfall", "-n", "U-238", "-m", "1 g", "--molmasse", "238"]) == 0
    assert "238 g/mol" in capsys.readouterr().out
    assert cli(["aufteilen", "-n", "P-32", "-m", "50 µg", "--spez-aktivitaet", "10 GBq/mg",
                "--intervall", "7 d", "--anzahl", "2"]) == 0
    out = capsys.readouterr().out
    assert "CIAAW" in out and "20,79 µg" in out and "29,21 µg" in out   # Summe 50 µg
    assert cli(["toechter", "-n", "U-238", "-m", "1 g", "--nach", "1000 a"]) == 0
    out = capsys.readouterr().out
    assert "MASSEN" in out.upper() and "Pb-206" in out
    assert cli(["toechter", "-n", "U-238", "-m", "1 g", "--nach", "1000 a",
                "--molmasse", "Cs-137=137"]) == 2
    assert "Cs-137" in capsys.readouterr().err


def test_cli_force(capsys, tmp_path):
    csv = tmp_path / "p.csv"
    args = ["aufteilen", "-n", "P-32", "-m", "37 MBq", "--zeiten", "0", "7 d", "--csv", str(csv)]
    assert cli(args) == 0 and csv.exists()
    capsys.readouterr()
    assert cli(args) == 2
    assert "--erzwingen" in capsys.readouterr().err
    assert cli(args + ["--erzwingen"]) == 0
    text = csv.read_text(encoding="utf-8-sig")
    assert "Masse / g" in text
    # Zahlen sprachunabhängig (TOOL-SPEC 8.5): Komma trennt, Punkt ist Dezimalzeichen
    first = text.splitlines()[1].split(",")
    assert len(first) == len(text.splitlines()[0].split(",")) and "." in first[6]


def test_gui_picker_mass_and_theme():
    """Nuklidauswahl, Molmasse und Farbschema in der Oberfläche."""
    tk = pytest.importorskip("tkinter")
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("kein Display vorhanden")
    from activity_partitioning.gui import App
    from activity_partitioning.gui_nuclides import NuclideDialog
    try:
        app = App(quiet=True)
    except tk.TclError:
        pytest.skip("Display nicht erreichbar")
    try:
        app.withdraw()
        # unbekanntes Nuklid: deutliche Meldung, kein Rechnen mit dem alten Nuklid
        app.v_nuclide.set("Xy-12")
        app.compute_plan()
        assert "Xy-12" in app.status.get() and "Auswählen" in app.status.get()
        assert app.nuclide_picker.mark.cget("text") == "✗"
        # Kleinschreibung wird beim Rechnen übernommen und normalisiert
        app.v_nuclide.set("p32")
        app.compute_plan()
        assert app.v_nuclide.get() == "P-32" and app.result.stock.nuclide.name == "P-32"
        assert app.nuclide_picker.mark.cget("text") == "✓"
        # Auswahldialog
        dialog = NuclideDialog(app, pick=app.nuclide_picker.set, purpose="Test", initial="P-32")
        dialog.v_search.set("S-35")
        dialog.refresh()
        dialog.take()
        assert app.v_nuclide.get() == "S-35"
        # Masse, Molmasse aus NucDB bzw. eigene
        app.v_nuclide.set("P-32")
        app.v_amount.set("1")
        app.v_amount_unit.set("µg")
        app.compute_plan()
        p32 = app.db.get("P-32")
        assert app.result.stock.amount_at(0) == pytest.approx(1e-6 / p32.molar_mass)
        assert "AME2020" in app.v_molar_hint.get()
        app.v_molar.set("32")
        app.compute_plan()
        assert app.result.stock.molar_mass == 32
        assert "eigene Angabe" in app.txt_summary.get("1.0", "end")
        # Kette: Mutter tippen ohne Enter -> wird beim Rechnen übernommen
        panel = app.chain_panel
        panel.v_head.set("u238")
        panel.v_amount.set("1")
        panel.v_amount_unit.set("g")
        panel.v_fw_closed.set(True)
        panel.v_times.set("1000 a")
        panel.compute_forward()
        assert panel.chain.head == "U-238"
        assert "MASSEN" in panel.txt_result.get("1.0", "end")
        # Farbschema ohne Neustart
        app.apply_theme("dark", save=False)
        app.update()
        app.apply_theme("light", save=False)
        app.update()
    finally:
        app.destroy()
