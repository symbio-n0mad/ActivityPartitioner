"""Tests für Zerfallsketten, Gleichgewichte und die Rückrechnung."""

import math

import pytest

from activity_partitioning.chains import (
    ChainError, DecayChain, age_from_initial, age_from_ratio, build_initial,
    members_in_equilibrium,
)
from activity_partitioning.cli import main as cli
from activity_partitioning.nuclides import Nuclide, NuclideDB, format_decays, parse_decays
from activity_partitioning.units import fmt_number, format_activity, format_duration

HOUR, DAY = 3600.0, 86400.0

#: Ketten, deren Numerik gegen radioactivedecay (ICRP-107) geprüft wird.
ICRP_HEADS = ("Mo-99", "Sr-90", "Ge-68", "W-188", "Sn-113", "Sr-82", "Cs-137", "Ba-140",
              "Ac-225", "Ti-44", "Zr-95", "Rb-81", "U-238", "Th-232", "U-235", "Np-237",
              "Pu-241")


@pytest.fixture(scope="module")
def db():
    """NucDB ohne Ergänzungsdatenbank (Tests lesen und schreiben nie das echte Overlay)."""
    return NuclideDB(overlay=False)


@pytest.fixture(scope="module")
def icrp():
    pytest.importorskip("radioactivedecay")
    from icrp_source import IcrpSource
    return IcrpSource()


def test_two_member_chain_matches_bateman_formula(db):
    chain = DecayChain(db, "Sr-90")
    assert chain.members == ["Sr-90", "Y-90", "Zr-90"]
    l1, l2 = chain.lam("Sr-90"), chain.lam("Y-90")
    n0 = 1e15
    solution = chain.solve({"Sr-90": n0})
    for t in (0.0, HOUR, 3 * DAY, 30 * DAY, 3650 * DAY):
        expected = l2 * n0 * l1 / (l2 - l1) * (math.exp(-l1 * t) - math.exp(-l2 * t))
        assert solution.activity("Y-90", t) == pytest.approx(expected, rel=1e-9, abs=1e-6)
        # Teilchenerhaltung: nichts verlässt die Kette
        assert sum(solution.atoms(n, t) for n in chain.members) == pytest.approx(n0, rel=1e-12)


def test_matches_reference_package(icrp):
    """Gegenprobe der Numerik mit radioactivedecay – mit denselben Daten (ICRP-107)."""
    import radioactivedecay as rd
    for head in ICRP_HEADS:
        chain = DecayChain(icrp, head)
        solution = chain.solve({head: 1.0 / chain.lam(head)})        # 1 Bq Mutter
        half = chain.nuclides[head].half_life_s
        for t in (0.01 * half, 0.3 * half, half, 5 * half):
            reference = rd.Inventory({head: 1.0}, "Bq").decay(t, "s").activities("Bq")
            for name in chain.radioactive:
                if reference[name] > 1e-12:
                    # 1e-6: Grenze ist die Gleitkomma-Rechnung von rd.Inventory
                    assert solution.activity(name, t) == pytest.approx(reference[name], rel=1e-6)


def test_stiff_chain_high_precision(icrp):
    """Ac-225-Kette: Mikrosekunden (Po-213) neben Tagen – gegen Hochpräzisions-Referenz."""
    import radioactivedecay as rd
    chain = DecayChain(icrp, "Ac-225")
    solution = chain.solve({"Ac-225": 1.0 / chain.lam("Ac-225")})
    reference = rd.InventoryHP({"Ac-225": 1.0}, "Bq").decay(3 * HOUR, "s").activities("Bq")
    for name in chain.radioactive:
        assert solution.activity(name, 3 * HOUR) == pytest.approx(float(reference[name]), rel=1e-12)


def test_equilibrium_ratios(db):
    chain = DecayChain(db, "Mo-99")
    l1, l2 = chain.lam("Mo-99"), chain.lam("Tc-99m")
    ratios = chain.equilibrium_ratios()
    assert ratios["Mo-99"] == 1.0
    branch = dict(chain.nuclides["Mo-99"].decays)["Tc-99m"]                # effektiv (NucDB)
    assert branch == pytest.approx(0.878, abs=1e-3)
    assert ratios["Tc-99m"] == pytest.approx(branch * l2 / (l2 - l1))      # transient
    assert ratios["Tc-99"] is None                                         # langlebiger als Mutter
    assert DecayChain(db, "Sr-90").equilibrium_ratios()["Y-90"] == pytest.approx(1.0, abs=1e-3)
    # Einstellzeit: danach liegt das Verhältnis innerhalb 1 % am Grenzwert, kurz davor nicht
    t_eq = chain.equilibrium_time()
    solution = chain.solve({"Mo-99": 1.0})

    def off(t):
        return abs(solution.activity("Tc-99m", t) / solution.activity("Mo-99", t)
                   / ratios["Tc-99m"] - 1)
    assert off(t_eq) == pytest.approx(0.01, rel=1e-3)
    assert off(0.9 * t_eq) > 0.01 > off(1.1 * t_eq)


def test_initial_equilibrium_stays_in_equilibrium(db):
    chain = DecayChain(db, "Ac-225")
    # Bi-209 ist in NucDB (zu Recht) radioaktiv, aber langlebiger als die Mutter:
    # kein Gleichgewicht möglich, also ausdrücklich abtrennen
    solution = chain.solve(build_initial(chain, "1 MBq", "gleichgewicht", separated=("Bi-209",)))
    ratios = {n: r for n, r in chain.equilibrium_ratios().items() if r is not None}
    assert "Bi-209" not in ratios and "Bi-213" in ratios
    for t in (0.0, HOUR, 5 * DAY):
        head = solution.activity("Ac-225", t)
        for name, ratio in ratios.items():
            assert solution.activity(name, t) / head == pytest.approx(ratio, rel=1e-9)
    # ausdrücklich vorgegebene Tochter ersetzt den Wert des Anfangszustands
    initial = build_initial(chain, "1 MBq", "nur-mutter", {"Bi-213": "2 kBq"})
    assert initial["Bi-213"] * chain.lam("Bi-213") == pytest.approx(2e3)


def test_age_from_ratio_roundtrip(db):
    chain = DecayChain(db, "Mo-99")
    solution = chain.solve({"Mo-99": 1e9 / chain.lam("Mo-99")})
    t_true = 10 * HOUR
    result = age_from_ratio(chain, "Tc-99m", solution.activity("Tc-99m", t_true),
                            solution.activity("Mo-99", t_true), 0.05)
    assert len(result.solutions) == 1
    estimate = result.solutions[0]
    assert estimate.time == pytest.approx(t_true, rel=1e-9)
    assert estimate.low < t_true < estimate.high < math.inf
    assert estimate.head_initial == pytest.approx(1e9)
    assert estimate.activities["Tc-99"] == pytest.approx(solution.activity("Tc-99", t_true))
    assert not result.warnings


def test_age_from_ratio_near_and_above_equilibrium(db):
    chain = DecayChain(db, "Mo-99")
    near = age_from_ratio(chain, "Tc-99m", 0.96, 1.0, 0.05)
    assert math.isinf(near.solutions[0].high)
    assert any("Gleichgewicht" in w for w in near.warnings)
    above_but_compatible = age_from_ratio(chain, "Tc-99m", 0.97, 1.0, 0.03)
    assert not above_but_compatible.solutions and above_but_compatible.min_age > DAY
    impossible = age_from_ratio(chain, "Tc-99m", 1.5, 1.0, 0.05)
    assert not impossible.solutions and impossible.min_age is None
    assert any("Annahme" in w for w in impossible.warnings)


def test_age_from_initial_is_ambiguous(db):
    chain = DecayChain(db, "Mo-99")
    solution = chain.solve({"Mo-99": 1e9 / chain.lam("Mo-99")})
    measured = solution.activity("Tc-99m", 10 * HOUR)
    result = age_from_initial(chain, "Tc-99m", measured, 1e9, 0.05)
    times = [e.time for e in result.solutions]
    assert len(times) == 2 and times[0] == pytest.approx(10 * HOUR, rel=1e-9)
    assert solution.activity("Tc-99m", times[1]) == pytest.approx(measured, rel=1e-9)
    assert any("mehrdeutig" in w for w in result.warnings)
    too_much = age_from_initial(chain, "Tc-99m", 2e9, 1e9)
    assert not too_much.solutions and any("Maximum" in w for w in too_much.warnings)
    # Die Mutter selbst als Messgröße: eindeutiges Alter
    only = age_from_initial(chain, "Mo-99", 0.5e9, 1e9)
    half = chain.nuclides["Mo-99"].half_life_s
    assert [e.time for e in only.solutions] == [pytest.approx(half, rel=1e-9)]


def test_members_in_equilibrium(db):
    chain = DecayChain(db, "Ac-225")
    result = members_in_equilibrium(chain, "Bi-213", 1e6, 0.05)
    ratios = chain.equilibrium_ratios()
    assert result.activities["Bi-213"] == pytest.approx(1e6)
    assert result.activities["Ac-225"] == pytest.approx(1e6 / ratios["Bi-213"])
    assert result.activities["Tl-209"] == pytest.approx(1e6 * ratios["Tl-209"] / ratios["Bi-213"])
    assert result.min_age == pytest.approx(chain.equilibrium_time())
    assert any("nicht bestimmbar" in w for w in result.warnings)
    with pytest.raises(ChainError):
        members_in_equilibrium(DecayChain(db, "Mo-99"), "Tc-99", 5.0)


class DictSource:
    """Kleine Datenquelle aus einem Dict (für Sonderfälle der Kettenlogik)."""

    def __init__(self, *nuclides):
        self.data = {n.name: n for n in nuclides}

    def __contains__(self, name):
        return name in self.data

    def get(self, name):
        if name not in self.data:
            raise KeyError(name)
        return self.data[name]


def test_chain_special_cases(db):
    # fehlende Tochter: Warnung statt stillschweigend "stabil" (NUCDB-INTEGRATION 3.2)
    source = DictSource(Nuclide("Aa-10", 1.0, "h", decays=(("Bb-10", 0.6), ("Cc-10", 0.4))),
                        Nuclide.stable_nuclide("Cc-10"))
    chain = DecayChain(source, "Aa-10")
    assert chain.members == ["Aa-10", "Cc-10"]
    assert any("Bb-10" in note and "fehlt" in note for note in chain.notes)
    source.data["Bb-10"] = Nuclide("Bb-10", 2.0, "h", decays=(("Cc-10", 1.0),))
    chain = DecayChain(source, "Aa-10")
    assert chain.members == ["Aa-10", "Bb-10", "Cc-10"] and not chain.notes
    # Mutter kurzlebiger als Tochter: kein Gleichgewicht
    assert chain.equilibrium_ratios()["Bb-10"] is None and chain.equilibrium_time() is None
    solution = chain.solve({"Aa-10": 1e6})
    assert solution.atoms("Cc-10", 1e9) == pytest.approx(1e6)        # am Ende alles stabil
    # gleiche Halbwertszeiten dürfen nicht durch null teilen
    source.data["Bb-10"] = Nuclide("Bb-10", 1.0, "h", decays=(("Cc-10", 1.0),))
    same = DecayChain(source, "Aa-10").solve({"Aa-10": 1e6})
    lam = math.log(2) / 3600
    assert same.atoms("Bb-10", 3600.0) == pytest.approx(0.6 * 1e6 * lam * 3600 * 0.5, rel=1e-6)
    # unbekannter Zerfall eines Glieds: Kette endet dort, mit Hinweis
    source.data["Bb-10"] = Nuclide("Bb-10", 1.0, "h")
    assert any("nicht bekannt" in note for note in DecayChain(source, "Aa-10").notes)
    # Kreis in den Daten
    source.data["Cc-10"] = Nuclide("Cc-10", 5.0, "h", decays=(("Aa-10", 1.0),))
    with pytest.raises(ChainError, match="Kreis"):
        DecayChain(source, "Aa-10")
    with pytest.raises(ChainError, match="stabil"):
        DecayChain(db, "Pb-206")
    with pytest.raises(ChainError):
        DecayChain(db, "Xx-1")
    with pytest.raises(ValueError):
        Nuclide("Aa-10", 1.0, "h", decays=(("Bb-10", 0.7), ("Cc-10", 0.4)))
    assert parse_decays("Tc-99m: 87,73 %; Tc-99: 0,1227") == (("Tc-99m", 0.8773), ("Tc-99", 0.1227))
    assert parse_decays(format_decays((("Y-90", 1.0),))) == (("Y-90", 1.0),)


def test_cli_chain_commands(capsys, tmp_path):
    assert cli(["kette"]) == 0
    assert "Mo-99" in capsys.readouterr().out
    assert cli(["kette", "-n", "Mo-99"]) == 0
    ratio = DecayChain(NuclideDB(overlay=False), "Mo-99").equilibrium_ratios()["Tc-99m"]
    assert fmt_number(ratio, 6) in capsys.readouterr().out

    png, csv = tmp_path / "k.png", tmp_path / "k.csv"
    assert cli(["toechter", "-n", "Mo-99", "-m", "1 GBq", "--nach", "6 h", "24 h",
                "--plot", str(png), "--csv", str(csv)]) == 0
    out = capsys.readouterr().out
    mo = DecayChain(NuclideDB(overlay=False), "Mo-99")
    solution = mo.solve({"Mo-99": 1e9 / mo.lam("Mo-99")})
    for t in (6 * HOUR, 24 * HOUR):
        assert format_activity(solution.activity("Tc-99m", t)) in out
    assert "ANNAHMEN" in out
    assert png.stat().st_size > 10_000 and csv.read_text(encoding="utf-8-sig").count("\n") == 3

    assert cli(["rueckrechnung", "-n", "Mo-99", "--gemessen", "Tc-99m=550 MBq", "--mutter",
                "900 MBq", "--unsicherheit", "5", "--messzeit", "10.11.2026 12:00",
                "--plot", str(png)]) == 2               # Datei gibt es schon
    assert "--erzwingen" in capsys.readouterr().err
    assert cli(["rueckrechnung", "-n", "Mo-99", "--gemessen", "Tc-99m=550 MBq", "--mutter",
                "900 MBq", "--unsicherheit", "5", "--messzeit", "10.11.2026 12:00",
                "--plot", str(png), "--erzwingen"]) == 0
    out = capsys.readouterr().out
    expected = age_from_ratio(mo, "Tc-99m", 550e6, 900e6, 0.05).solutions[0].time
    assert format_duration(expected) in out and "10.11.2026 02:2" in out

    assert cli(["rueckrechnung", "-n", "Sr-90", "--gemessen", "Y-90=12 kBq",
                "--gleichgewicht", "--plot", str(png), "--erzwingen"]) == 0
    assert "Mindestalter" in capsys.readouterr().out
    assert cli(["rueckrechnung", "-n", "Mo-99", "--gemessen", "Tc-99m=2 GBq",
                "--mutter-anfang", "1 GBq"]) == 1
    assert "KEINE LÖSUNG" in capsys.readouterr().out
    assert cli(["toechter", "-n", "Pb-206", "-m", "1 GBq"]) == 2        # stabil


def test_gui_chain_page():
    """Seite „Zerfallsketten“: Annahmen werden abgefragt, beide Richtungen rechnen."""
    import os
    tk = pytest.importorskip("tkinter")
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("kein Display vorhanden")
    from activity_partitioning.gui import App
    try:
        app = App(quiet=True)
    except tk.TclError:
        pytest.skip("Display nicht erreichbar")
    try:
        app.withdraw()
        panel = app.chain_panel
        assert panel.v_head.get() == "Mo-99" and panel.v_member.get() == "Tc-99m"

        panel.compute_forward()                           # Annahme noch nicht bestätigt
        assert panel.last is None and "Geschlossenes System" in app.status.get()
        panel.v_fw_closed.set(True)
        panel.v_extra.set("Tc-99m=200 MBq")
        panel.compute_forward()
        solution = panel.last["solution"]
        assert solution.activity("Tc-99m", 0.0) == pytest.approx(2e8)
        assert "ANNAHMEN" in panel.txt_result.get("1.0", "end")
        panel.v_log.set(True)
        panel.refresh_output()

        panel.compute_inverse()                           # Annahmen fehlen
        assert panel.last["kind"] == "forward"
        panel.v_inv_closed.set(True)
        panel.v_inv_second.set(True)
        panel.compute_inverse()                           # Gleichgewicht
        ratio = panel.chain.equilibrium_ratios()["Tc-99m"]
        assert panel.last["result"].activities["Mo-99"] == pytest.approx(550e6 / ratio, rel=1e-9)

        panel.v_task.set("verhaeltnis")
        panel._task_changed()
        assert not panel.v_inv_second.get()               # neue Aussage -> neu bestätigen
        panel.v_inv_second.set(True)
        panel.v_head_value.set("900")
        panel.compute_inverse()
        expected = age_from_ratio(panel.chain, "Tc-99m", 550e6, 900e6, 0.05).solutions[0].time
        assert panel.last["result"].solutions[0].time == pytest.approx(expected, rel=1e-9)

        panel.v_task.set("anfang")
        panel._task_changed()
        panel.v_inv_second.set(True)
        panel.v_head_initial.set("1000")
        panel.compute_inverse()
        assert len(panel.last["result"].solutions) == 2
        assert "mehrdeutig" in panel.txt_result.get("1.0", "end")

        panel.v_head.set("Ac-225")
        panel.load_chain()
        assert "Po-213" in panel.txt_chain.get("1.0", "end")
        app.update()
    finally:
        app.destroy()


# --------------------------------------------------------------------------
# Etappe 2: große Zerfallsreihen, Diagrammauswahl, Töchter im Aufteilungsplan
# --------------------------------------------------------------------------

SERIES = ("U-238", "Th-232", "U-235", "Np-237")
YEAR_ICRP = 365.2422 * DAY          # Jahresdefinition in radioactivedecay/ICRP-107


@pytest.mark.parametrize("head", SERIES)
def test_series_against_high_precision_reference(icrp, head):
    """Die vier Reihen über Sekunden bis 10⁹ Jahre gegen die Hochpräzisions-Referenz."""
    import radioactivedecay as rd
    chain = DecayChain(icrp, head)
    solution = chain.solve({head: 1.0 / chain.lam(head)})
    for t in (60.0, 30 * DAY, 1e4 * YEAR_ICRP, 1e9 * YEAR_ICRP):
        reference = rd.InventoryHP({head: 1.0}, "Bq").decay(t, "s").activities("Bq")
        for name in chain.radioactive:
            expected = float(reference[name])
            if expected > 1e-100:
                assert solution.activity(name, t) == pytest.approx(expected, rel=1e-9), name


def test_series_structure_and_speed(db):
    import time
    # Np-237: Bi-209 (T½ ≈ 2·10¹⁹ a) gilt als praktisch stabil und beendet die Reihe
    expected_end = {"U-238": "Pb-206", "Th-232": "Pb-208", "U-235": "Pb-207", "Np-237": "Bi-209"}
    for head, end in expected_end.items():
        start = time.perf_counter()
        chain = DecayChain(db, head)
        assert chain.members[-1] == end and end not in chain.radioactive
        # Koeffizienten bleiben klein -> Abschneiden bei λt > 2000 ist unbedenklich
        solution = chain.solve({head: 1.0})
        assert max(abs(c) for row in solution.coeff.values() for c in row.values()) < 1e3
        t_eq = chain.equilibrium_time()
        assert time.perf_counter() - start < 5.0
        ratios = {n: r for n, r in chain.equilibrium_ratios().items() if r is not None}
        # säkular: alle Glieder außer extrem langlebigen (Bi-209) im Gleichgewicht
        assert set(chain.radioactive) - set(ratios) <= {"Bi-209"}
        sol = chain.solve({head: 1e20})
        head_activity = sol.activity(head, 1.5 * t_eq)
        for name, ratio in ratios.items():
            assert sol.activity(name, 1.5 * t_eq) == pytest.approx(head_activity * ratio, rel=0.01)
    u238 = DecayChain(db, "U-238")
    assert {"Th-234", "Pa-234m", "U-234", "Th-230", "Ra-226", "Rn-222", "Pb-210",
            "Po-210"} <= set(u238.radioactive)
    assert u238.equilibrium_time() / (365.25 * DAY) == pytest.approx(1.76e6, rel=0.02)
    assert "SF" not in u238.nuclides                      # Spaltung hat keine Tochter


def test_dating_with_long_series(db):
    """Th-230/U-238-Verhältnis aus 200 ka alter Probe wird zurückgerechnet."""
    chain = DecayChain(db, "U-238")
    t_true = 2e5 * 365.25 * DAY
    sol = chain.solve({"U-238": 1e20})
    result = age_from_ratio(chain, "Th-230", sol.activity("Th-230", t_true),
                            sol.activity("U-238", t_true), 0.02)
    assert len(result.solutions) == 1
    assert result.solutions[0].time == pytest.approx(t_true, rel=1e-9)
    assert result.solutions[0].low < t_true < result.solutions[0].high


def test_partial_equilibrium_horizon(db):
    """Pu-241: Am-241 ist langlebiger -> kein Gleichgewicht, Zeitachse zeigt das Anreichern."""
    chain = DecayChain(db, "Pu-241")
    assert chain.equilibrium_ratios()["Am-241"] is None
    assert chain.default_horizon() == pytest.approx(5 * chain.nuclides["Pu-241"].half_life_s)


def test_plot_member_selection(db, tmp_path):
    from activity_partitioning.plotting import chain_styles, default_plot_members, plot_chain
    chain = DecayChain(db, "U-238")
    default = default_plot_members(chain)
    assert default[0] == "U-238" and len(default) == 8
    assert {"U-234", "Th-230", "Ra-226", "Pb-210"} <= set(default)
    styles = chain_styles(chain)
    assert len({styles[n] for n in chain.radioactive}) == len(chain.radioactive)   # eindeutig
    assert len({styles[n][0] for n in default}) == 8                                # 8 Farben
    assert DecayChain(db, "Mo-99").radioactive == default_plot_members(DecayChain(db, "Mo-99"))
    sol = chain.solve({"U-238": 1e22})
    fig = plot_chain(sol, 3e6 * 365.25 * DAY, marks=[1e3 * 365.25 * DAY], log=True,
                     log_time=True, measured=[("Rn-222", 1e5 * 365.25 * DAY, 1e3)])
    labels = [t.get_text() for t in fig.axes[0].get_legend().get_texts()]
    assert "Rn-222" in labels and any("weitere Glieder" in t for t in labels)
    fig.savefig(tmp_path / "u238.png")
    fig = plot_chain(sol, 1e6 * 365.25 * DAY, members=list(chain.radioactive))
    labels = [t.get_text() for t in fig.axes[0].get_legend().get_texts()]
    assert not any("weitere Glieder" in t for t in labels)


def test_portion_daughters(db):
    from activity_partitioning.chains import portion_daughters
    from activity_partitioning.core import Request, Stock, solve_plan, split_equally
    # Sr-90 im Gleichgewicht: jede Portion bringt gleich viel Y-90 mit
    sr = DecayChain(db, "Sr-90")
    plan = split_equally(Stock(sr.nuclides["Sr-90"], 37e3, volume=1e-3), [0, 30 * DAY, 60 * DAY])
    data = portion_daughters(plan, sr, "gleichgewicht")
    ratio = sr.equilibrium_ratios()["Y-90"]
    for portion, w in zip(data.portions, plan.withdrawals):
        assert portion["Sr-90"] == pytest.approx(w.activity, rel=1e-9)
        assert portion["Y-90"] == pytest.approx(w.activity * ratio, rel=1e-9)
    assert data.rest["Sr-90"] == 0 and data.rest["Y-90"] == 0

    # Mo-99 frisch: Tc-99m wächst ein; Summe aus Portionen + Rest = unangetasteter Vorrat
    mo = DecayChain(db, "Mo-99")
    stock = Stock(mo.nuclides["Mo-99"], 10e9)
    plan = solve_plan(stock, [Request.fixed(0, 1e9), Request.fixed(DAY, 2e9)])
    data = portion_daughters(plan, mo, "nur-mutter")
    assert data.portions[0]["Tc-99m"] == 0
    assert data.portions[1]["Mo-99"] == pytest.approx(2e9)
    full = mo.solve({"Mo-99": 10e9 / mo.lam("Mo-99")})
    # zurückgerechnet auf denselben Zeitpunkt (t = 1 d) ergeben Portion 2 + Rest den Anteil
    fraction_1 = plan.withdrawals[0].fraction
    assert data.portions[1]["Tc-99m"] + data.rest["Tc-99m"] == pytest.approx(
        (1 - fraction_1) * full.activity("Tc-99m", DAY), rel=1e-9)
    assert "Tc-99" in data.hidden
    # Entnahme vor dem Referenzzeitpunkt / falsche Kette
    early = split_equally(stock, [-DAY, DAY])
    with pytest.raises(ChainError, match="Referenzzeitpunkt"):
        portion_daughters(early, mo, "nur-mutter")
    with pytest.raises(ChainError):
        portion_daughters(plan, sr, "nur-mutter")


def test_cli_series_and_daughters(capsys, tmp_path):
    png = tmp_path / "u.png"
    assert cli(["toechter", "-n", "U-238", "-m", "4,2 mmol", "--nach", "1e5 a", "--log",
                "--log-zeit", "--glieder", "U-238", "U-234", "Th-230", "--plot", str(png)]) == 0
    out = capsys.readouterr().out
    assert "Pb-206" in out and png.stat().st_size > 10_000
    assert cli(["toechter", "-n", "U-238", "-m", "1 Bq", "--glieder", "P-32"]) == 2
    assert "Nicht in der Zerfallskette" in capsys.readouterr().err

    assert cli(["aufteilen", "-n", "Sr-90", "-m", "37 kBq", "--intervall", "30 d", "--anzahl",
                "3", "--toechter", "gleichgewicht"]) == 0
    out = capsys.readouterr().out
    assert "TÖCHTER JE PORTION" in out and "Homogene Lösung" in out and "Y-90" in out
    assert cli(["reichweite", "-n", "Ra-226", "-m", "10 kBq", "--je", "1 kBq", "--intervall",
                "30 d", "--toechter", "gleichgewicht"]) == 0
    assert "Rn-222" in capsys.readouterr().out
    # NucDB kennt für jedes radioaktive Nuklid die Zerfallswege (P-32 → S-32)
    assert cli(["aufteilen", "-n", "P-32", "-m", "1 MBq", "--zeiten", "0",
                "--toechter", "nur-mutter"]) == 0
    assert "TÖCHTER JE PORTION" in capsys.readouterr().out


def test_gui_series_and_daughters():
    import os
    tk = pytest.importorskip("tkinter")
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("kein Display vorhanden")
    from activity_partitioning.gui import App
    try:
        app = App(quiet=True)
    except tk.TclError:
        pytest.skip("Display nicht erreichbar")
    try:
        app.withdraw()
        # Aufteilen: Töchter wählbar (NucDB kennt die Zerfallswege aller Nuklide)
        app.v_nuclide.set("Sr-90")
        assert str(app.cb_daughters.cget("state")) == "readonly"
        app.v_daughters.set("ausweisen – Referenz: Gleichgewicht")
        app.compute_plan()
        rows = [app.tv_daughters.item(i, "values") for i in app.tv_daughters.get_children()]
        assert rows[-1][0] == "Rest" and len(rows) == 5
        assert "Y-90" in app.tv_daughters.cget("columns")
        app.v_nuclide.set("Pb-206")                       # stabil: keine Töchter
        assert app.v_daughters.get() == "nicht ausweisen"

        # Ketten-Seite: U-238 mit Auswahl und log. Zeitachse
        panel = app.chain_panel
        panel.v_head.set("U-238")
        panel.load_chain()
        members = len(panel.chain.radioactive)
        assert len(panel.member_vars) == members and len(panel.selected_members()) == 8
        panel.v_fw_closed.set(True)
        panel.v_amount.set("1")
        panel.v_amount_unit.set("mmol")
        panel.v_times.set("1000 a; 1e6 a")
        panel.v_log_time.set(True)
        panel.compute_forward()
        assert panel.last["t_end"] is None
        panel.member_vars["Rn-222"].set(True)
        panel.refresh_output()
        labels = [t.get_text() for t in panel.figure.axes[0].get_legend().get_texts()]
        assert "Rn-222" in labels
        panel._select_members(True)
        assert len(panel.selected_members()) == members
        assert f"{members}/{members}" in str(panel.mb_members.cget("text"))
        app.update()
    finally:
        app.destroy()


# --------------------------------------------------------------------------
# Anfangszustand "Gleichgewicht außer abgetrennten Gliedern"
# --------------------------------------------------------------------------

def test_parse_separated(db):
    from activity_partitioning.chains import parse_separated
    chain = DecayChain(db, "U-238")
    assert parse_separated(chain, "Th") == ("Th-234", "Th-230")
    assert parse_separated(chain, "th-230; Ra") == ("Th-230", "Ra-226")
    below = parse_separated(chain, "ab Ra-226")
    assert below[0] == "Ra-226" and "Po-210" in below and "Th-230" not in below
    assert parse_separated(chain, "") == ()
    for bad in ("U", "U-238", "Xx", "Cs-137", "ab P-32"):
        with pytest.raises(ChainError):
            parse_separated(chain, bad)


def test_th230_u_dating(db):
    """Klassische Th-230/U-Datierung: U-234 im Gleichgewicht, Thorium bei t = 0 abgetrennt."""
    from activity_partitioning.chains import parse_separated
    chain = DecayChain(db, "U-238")
    separated = parse_separated(chain, "Th")
    year = 365.25 * DAY
    # Näherung: A(Th-230)/A(U-238) = 1 - exp(-λ230 t)  (U-234 im Gleichgewicht)
    result = age_from_ratio(chain, "Th-230", 0.5, 1.0, 0.02, separated)
    estimate = result.solutions[0]
    textbook = math.log(2) / chain.lam("Th-230")
    assert estimate.time == pytest.approx(textbook, rel=5e-4)
    assert estimate.low < estimate.time < estimate.high
    assert "abgetrennten (Th-234, Th-230)" in result.assumptions[1]
    # Gegenprobe: Vorwärtsrechnung mit demselben Anfangszustand liefert das Verhältnis
    initial = build_initial(chain, "1 Bq", "gleichgewicht", separated=separated)
    solution = chain.solve(initial)
    assert solution.activity("Th-230", estimate.time) / solution.activity("U-238", estimate.time) \
        == pytest.approx(0.5, rel=1e-9)
    assert solution.activity("U-234", 0.0) == pytest.approx(chain.equilibrium_ratios()["U-234"])
    assert solution.activity("Th-230", 0.0) == 0.0
    # "nur Mutter" ergäbe ein ganz anderes Alter – der Anfangszustand zählt
    pure = age_from_ratio(chain, "Th-230", 0.5, 1.0, 0.02)
    assert pure.solutions[0].time > 4 * estimate.time
    # Anfangsmenge bekannt funktioniert ebenso
    by_initial = age_from_initial(chain, "Th-230", solution.activity("Th-230", 1e5 * year),
                                  1.0, 0.0, separated)
    assert by_initial.solutions[0].time == pytest.approx(1e5 * year, rel=1e-9)


def test_dating_rejects_unchanging_ratio(db):
    from activity_partitioning.chains import parse_separated
    chain = DecayChain(db, "U-238")
    with pytest.raises(ChainError, match="praktisch im Gleichgewicht"):
        age_from_ratio(chain, "U-234", 0.9, 1.0, 0.02, parse_separated(chain, "Th"))
    too_high = age_from_ratio(chain, "Th-230", 1.3, 1.0, 0.02, parse_separated(chain, "Th"))
    assert not too_high.solutions and "gewählten Anfangszustand" in too_high.warnings[0]
    # Glied ohne Gleichgewicht muss ausdrücklich abgetrennt werden
    mo = DecayChain(db, "Mo-99")
    with pytest.raises(ChainError, match="als abgetrennt angeben"):
        build_initial(mo, "1 GBq", "gleichgewicht")
    assert "Tc-99" not in build_initial(mo, "1 GBq", "gleichgewicht", separated=("Tc-99",))


def test_cli_separated(capsys, tmp_path):
    png = tmp_path / "th.png"
    assert cli(["rueckrechnung", "-n", "U-238", "--gemessen", "Th-230=0,5 Bq", "--mutter", "1 Bq",
                "--abgetrennt", "Th", "--unsicherheit", "2", "--log-zeit", "--plot", str(png)]) == 0
    out = capsys.readouterr().out
    from activity_partitioning.chains import parse_separated
    u238 = DecayChain(NuclideDB(overlay=False), "U-238")
    expected = age_from_ratio(u238, "Th-230", 0.5, 1.0, 0.02,
                              parse_separated(u238, "Th")).solutions[0].time
    assert format_duration(expected) in out and "abgetrennten (Th-234, Th-230)" in out
    assert png.stat().st_size > 10_000
    assert cli(["rueckrechnung", "-n", "U-238", "--gemessen", "Th-230=0,5 Bq",
                "--gleichgewicht", "--abgetrennt", "Th"]) == 2
    assert cli(["toechter", "-n", "U-238", "-m", "1 Bq", "--abgetrennt", "Th"]) == 2
    capsys.readouterr()
    assert cli(["toechter", "-n", "U-238", "-m", "1 Bq", "--anfang", "gleichgewicht",
                "--abgetrennt", "ab Th-230", "--nach", "1e4 a"]) == 0
    assert "abgetrennten (Th-230, Ra-226" in capsys.readouterr().out


def test_gui_separated():
    import os
    tk = pytest.importorskip("tkinter")
    if not os.environ.get("DISPLAY") and os.name != "nt":
        pytest.skip("kein Display vorhanden")
    from activity_partitioning.gui import App
    try:
        app = App(quiet=True)
    except tk.TclError:
        pytest.skip("Display nicht erreichbar")
    try:
        app.withdraw()
        panel = app.chain_panel
        panel.v_head.set("U-238")
        panel.load_chain()
        # Zustand ist bei der Gleichgewichts-Aufgabe gesperrt
        panel._task_changed()
        assert str(panel.rb_partial.cget("state")) == "disabled"
        panel.v_task.set("verhaeltnis")
        panel._task_changed()
        assert str(panel.e_inv_sep.cget("state")) == "disabled"
        panel.v_inv_state.set("teilweise")
        panel._task_changed()
        assert str(panel.e_inv_sep.cget("state")) == "normal"
        assert "außer den abgetrennten" in str(panel.chk_second.cget("text"))
        panel.v_member.set("Th-230")
        panel.v_measured.set("0,5")
        panel.v_measured_unit.set("Bq")
        panel.v_head_value.set("1")
        panel.v_head_unit.set("Bq")
        panel.v_inv_closed.set(True)
        panel.v_inv_second.set(True)
        panel.compute_inverse()                       # Liste fehlt
        assert panel.last is None and "abgetrennt" in app.status.get()
        panel.v_inv_sep.set("Th")
        panel.compute_inverse()
        estimate = panel.last["result"].solutions[0]
        assert estimate.time / (365.25 * DAY) == pytest.approx(7.537e4, rel=1e-3)
        # Vorwärts: "außer" nur beim Gleichgewicht
        panel.v_fw_closed.set(True)
        panel.v_amount.set("1")
        panel.v_amount_unit.set("Bq")
        panel.v_fw_sep.set("Th")
        panel.compute_forward()
        assert "Gleichgewicht" in app.status.get()
        panel.v_state.set("gleichgewicht")
        panel.compute_forward()
        assert panel.last["solution"].activity("Th-230", 0.0) == 0.0
        app.update()
    finally:
        app.destroy()
