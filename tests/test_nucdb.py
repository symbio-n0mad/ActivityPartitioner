"""Anbindung an NucDB: Daten, Suche, Ergänzungsdatenbank, Einstellung, Übernahme alter Dateien.

Alle Tests schreiben nur in temporäre Ordner (conftest.py), nie in die echte
Ergänzungsdatenbank des Benutzers.
"""

import json
import math

import pytest

from activity_partitioning import migration, nuclides
from activity_partitioning.chains import DecayChain
from activity_partitioning.nuclides import NuclideDB, NuclideDBError
from activity_partitioning.units import TIME_UNITS

DAY = 86400.0


@pytest.fixture
def overlay_db(tmp_path):
    """NucDB mit eigener, leerer Ergänzungsdatenbank im Temp-Ordner."""
    return NuclideDB(overlay=tmp_path / "overlay")


def test_effective_branching_and_isomer_feeding():
    db = NuclideDB(overlay=False)
    mo = dict(db.get("Mo-99").decays)
    assert mo["Tc-99m"] == pytest.approx(0.8778, abs=1e-4)       # INTEGRATION 3.2
    assert mo["Tc-99"] == pytest.approx(0.1222, abs=1e-4)
    assert sum(mo.values()) == pytest.approx(1.0, abs=1e-6)
    assert dict(db.get("Cs-137").decays)["Ba-137m"] == pytest.approx(0.947, abs=1e-3)
    assert db.get("P-32").source == "DDEP"


def test_year_definition_from_nucdb():
    """Jahr = 365,2422 d an genau einer Stelle (NucDB)."""
    assert TIME_UNITS["a"] == pytest.approx(365.2422 * DAY)
    assert TIME_UNITS["w"] == 7 * DAY


def test_search_and_lists():
    db = NuclideDB(overlay=False)
    assert db.search("32p")[0] == "P-32"
    tc = db.search("Tc")
    assert tc[0] == "Tc-99m" and all(n.startswith("Tc-") for n in tc)
    assert db.search("")[:3] == ["H-3", "C-11", "C-14"]
    names = db.names()
    assert len(names) > 2500 and "U-238" in names and "Pb-206" not in names
    assert len(db.db.nuclides()) >= 4454


def test_chain_from_nucdb_has_no_gaps():
    chain = DecayChain(NuclideDB(overlay=False), "U-238")
    assert chain.members[0] == "U-238" and chain.members[-1] == "Pb-206"
    assert not chain.notes
    th234 = dict(chain.nuclides["Th-234"].decays)
    assert th234["Pa-234m"] == pytest.approx(0.9933, abs=1e-4)


def test_overlay_own_nuclide_and_value(overlay_db, tmp_path):
    db = overlay_db
    assert db.can_write and db.user_entries() == []
    # eigenes Nuklid samt Zerfallsweg (Töchter müssen existieren)
    name = db.save_user_nuclide("Fe-80", half_life="65,94 h", decays=[("Pb-206", 1.0)],
                                note="Test")
    assert name == "Fe-80" and db.has_user_entry("Fe-80")
    own = db.get("Fe-80")
    assert own.user and own.half_life_s == pytest.approx(65.94 * 3600)
    assert own.decays == (("Pb-206", 1.0),)
    assert DecayChain(db, "Fe-80").members == ["Fe-80", "Pb-206"]
    # Zerfallskonstante statt Halbwertszeit
    db.save_user_nuclide("Fe-85", half_life="2.9e-6 1/s")
    assert db.get("Fe-85").half_life_s == pytest.approx(math.log(2) / 2.9e-6)
    # zentrales Nuklid: nur eigene Halbwertszeit, übersteuert die zentrale
    central = db.get("P-32").half_life_s
    db.save_user_nuclide("P-32", half_life="14,3 d")
    assert db.get("P-32").half_life_s == pytest.approx(14.3 * DAY)
    with pytest.raises(NuclideDBError, match="zentralen Datenbank"):
        db.save_user_nuclide("P-32", half_life=None, stable=True)
    db.remove_user_entry("P-32")
    assert db.get("P-32").half_life_s == pytest.approx(central)
    # Fehlerfälle
    with pytest.raises(NuclideDBError):
        db.save_user_nuclide("Sn-150", half_life="1 h", decays=[("Yy-1", 1.0)])
    with pytest.raises(NuclideDBError):
        db.save_user_nuclide("kein Name", half_life="1 h")
    with pytest.raises(NuclideDBError):
        db.remove_user_entry("Co-60")                    # zentrale Nuklide nicht löschbar
    # andere Instanz (anderes Programm) sieht die Einträge
    other = NuclideDB(overlay=tmp_path / "overlay")
    assert "Fe-80" in other.user_entries()


def test_overlay_central_values_and_molar_mass(overlay_db):
    db = overlay_db
    p32 = db.get("P-32")
    mo99_decays = db.get("Mo-99").decays
    # nichts geändert -> klare Meldung statt eines leeren Eintrags
    with pytest.raises(NuclideDBError, match="Keine Änderung"):
        db.save_user_nuclide("P-32", half_life=f"{p32.half_life_s} s")
    plan = db.plan_user_entry("P-32", half_life=None, molar_mass=32.0)
    assert len(plan) == 1 and "Molmasse" in plan[0]
    db.save_user_nuclide("P-32", half_life=None, molar_mass=32.0)
    assert db.get("P-32").molar_mass == pytest.approx(32.0, rel=1e-9)
    assert db.molar_mass_for("P-32")[0] == pytest.approx(32.0, rel=1e-9)
    # eigene Zerfallswege eines zentralen Nuklids ersetzen alle Zweige
    db.save_user_nuclide("Mo-99", half_life=None, decays=[("Tc-99m", 1.0)])
    assert db.get("Mo-99").decays == (("Tc-99m", 1.0),)
    assert set(db.user_entries()) >= {"P-32", "Mo-99"}
    db.remove_user_entry("Mo-99")
    db.remove_user_entry("P-32")
    assert db.get("Mo-99").decays == mo99_decays
    assert db.get("P-32").molar_mass == pytest.approx(p32.molar_mass)
    assert db.user_entries() == []


def test_overlay_disabled():
    db = NuclideDB(overlay=False)
    assert not db.can_write
    with pytest.raises(NuclideDBError):
        db.save_user_nuclide("Fe-80", half_life="1 h")


def test_reload_if_changed(overlay_db, tmp_path):
    other = NuclideDB(overlay=tmp_path / "overlay")
    assert not overlay_db.reload_if_changed()
    other.save_user_nuclide("Fe-80", half_life="1 h", decays=[("Pb-206", 1.0)])
    assert "Fe-80" not in overlay_db.user_entries() or overlay_db.reload_if_changed() is not None
    overlay_db.reload_if_changed()
    assert "Fe-80" in overlay_db


def test_database_setting(tmp_path):
    assert nuclides.configured_database_path() is None
    with pytest.raises(NuclideDBError):
        nuclides.open_nucdb(tmp_path / "leer", overlay=False)
    from nucdb import NucDB
    real = NucDB(overlay=False).location
    nuclides.set_database_path(real)
    assert nuclides.configured_database_path() == real
    assert NuclideDB(overlay=False).path == real
    nuclides.set_database_path(tmp_path / "gibt-es-nicht")
    with pytest.raises(NuclideDBError):
        NuclideDB(overlay=False)
    assert nuclides.open_nucdb(overlay=False, use_setting=False).location == real
    nuclides.set_database_path(None)
    assert nuclides.configured_database_path() is None


def test_describe_names_sources():
    lines = NuclideDB(overlay=False).describe()
    text = "\n".join(lines)
    assert "CC BY 4.0" in text and "DDEP" in text and "NUBASE2020" in text
    assert any("Datenstand" in line for line in lines)


def test_migration_of_legacy_user_file(overlay_db):
    """Alte eigene Datei: nur Unbekanntes wird übernommen, Töchter zuerst, dann umbenannt."""
    legacy = nuclides.settings_path().with_name("nuclides.json")
    legacy.parent.mkdir(parents=True, exist_ok=True)
    legacy.write_text(json.dumps({"nuklide": [
        {"name": "Pb-250", "halbwertszeit": 2.0, "einheit": "a",
         "zerfaelle": [{"tochter": "Au-250", "anteil": 1.0}]},
        {"name": "Au-250", "stabil": True},
        {"name": "P-32", "halbwertszeit": 14.268, "einheit": "d"},      # kennt NucDB
    ]}), encoding="utf-8")
    assert migration.legacy_files() == [legacy]
    message = migration.migration_message(overlay_db)
    assert "Pb-250" in message and "Au-250" in message and "P-32" not in message.split(":", 1)[1]
    assert not legacy.exists() and legacy.with_name("nuclides.json.migriert").exists()
    assert overlay_db.get("Au-250").stable
    # altes Format rechnete mit 365,25 d pro Jahr
    assert overlay_db.get("Pb-250").half_life_s == pytest.approx(2 * 365.25 * DAY)
    assert migration.migration_message(overlay_db) is None              # nur einmal


def test_shared_database_is_opened_once():
    first = nuclides.shared_database()
    assert nuclides.shared_database() is first
    nuclides.reset_shared_database()
    assert nuclides.shared_database() is not first
