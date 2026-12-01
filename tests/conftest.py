"""Gemeinsame Einstellungen der Tests.

* Sprache: Die meisten Tests prüfen deutsche Ausgaben.  Damit sie unabhängig
  von der Systemsprache und einer gespeicherten Einstellung laufen, wird die
  Sprache für jeden Test auf Deutsch gesetzt; Tests der englischen
  Oberfläche schalten selbst um (und werden danach zurückgesetzt).
* NucDB: Tests schreiben **nie** in die echte Ergänzungsdatenbank des
  Benutzers und lesen auch keine (NUCDB-INTEGRATION 1.6).  Benutzer- und
  Datenordner zeigen deshalb in ein temporäres Verzeichnis; damit findet
  NucDB auch keine NucOffice-Datenbank und nimmt die Momentaufnahme aus dem
  Paket ``nucdb``.
"""

import pytest

from activity_partitioning import i18n, nuclides


@pytest.fixture(autouse=True)
def german(monkeypatch, tmp_path):
    monkeypatch.setenv("ACTPART_LANG", "de")
    monkeypatch.delenv("ACTPART_DB", raising=False)
    # Einstellungen und NucDB-Ergänzungsdatenbank des Benutzers nicht anfassen
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("APPDATA", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "data"))
    nuclides.reset_shared_database()
    i18n.set_language("de")
    yield
    i18n.set_language("de")
    nuclides.reset_shared_database()
