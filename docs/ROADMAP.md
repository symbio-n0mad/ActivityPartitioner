# Offene Punkte / Ideen für später

## Abgeschlossen: Umstellung auf NucDB 1.1 (24.–26.11.2026, Version 2.0.0)

Vorgaben aus dem Projekt `nc-database-editor` (Spezifikation **1.1**, Stand 24.11.2026):

* `/home/user/Code/nc-database-editor/docs/NUCDB-SPEC.md` – Format, Regeln, Lese-API
* `/home/user/Code/nc-database-editor/docs/NUCDB-INTEGRATION.md` – Abschnitt 1 (alle Tools)
  und Abschnitt 3 (ActivityPartitioner)

Auftrag laut Abnahmeliste (INTEGRATION 7):

- [x] Halbwertszeiten und Zerfallswege aus NucDB; eigene `data/nuclides.json`,
      `ACTPART_DB`, `--db` und `user_db_path()` entfallen
- [x] Ketten mit `db.chain(…, min_branching=1e-6, include_unknown=False)` und
      `effective_branching`; fehlende Töchter/offene Enden als Warnung
- [x] Eigene Nuklide und Werte nur über `db.user` (gemeinsame Ergänzungsdatenbank),
      mit Rückfrage; `OverlayLockedError` abfangen; `reload_if_changed()` in der GUI
- [x] Einmalige Übernahme der bisherigen Nutzerdatei in die Ergänzungsdatenbank
- [x] Zeiteinheiten und Halbwertszeit-Eingabe über `nucdb.units` (Jahr = 365,2422 d)
- [x] Einstellung „Nukliddatenbank“ (Pfad, leer = automatisch); „Über …“ zeigt
      `db.location`, `db.data_version` und die Quellennennung (CC BY 4.0)
- [x] Suche/Filter für 4454 Nuklide in GUI und Kommandozeile
- [x] `build.py` mit `--collect-data nucdb`, Selbsttest prüft die mitgepackte Datenbank
- [x] Lizenz GPL-3.0-or-later (`LICENSE`, `pyproject.toml`)
- [x] `nucdb` als Abhängigkeit mit Release-Tag – seit 2.1.0
      `nucdb @ git+https://github.com/symbio-n0mad/NucDB.git@v1.4.0` (Molmassen ab 1.4)
- (entfällt für dieses Tool: Prompt-Gammas – werden nicht verwendet)

Tests (112) auf NucDB umgestellt; der Numerik-Abgleich mit `radioactivedecay`
läuft über eine eigene ICRP-107-Testdatenquelle. Englische Texte und Doku
angepasst. Ein neues AppImage wird vorerst nicht gebaut: Das Tool soll
künftig über NucOffice installiert werden (`build.py` bleibt als Option).
**Überholt (30.11.2026):** Jedes Tool muss auch als eigenständiges Programmpaket
(AppImage/Windows) vorliegen, NucOffice ist nur optional – siehe nächster Abschnitt.

## Abgeschlossen: Vorgaben der Tool-Familie (TOOL-SPEC 0.2), Version 2.1.0 (1.12.2026)

Vorgabe: `/home/user/Code/NucOffice/docs/TOOL-SPEC.md` Version 0.2, Abschnitte 7–12.

| Vorgabe | Umsetzung |
|---|---|
| Eigenständig (7) | ✅ NucDB-Daten aus dem Paket `nucdb`, kein Bezug auf NucOffice |
| Kommandozeile (8) | ✅ `--version`, `--lang`, Rückgabewerte 0/1/2, Fehler auf stderr, `--erzwingen`/`--force` statt stillem Überschreiben, CSV-Zahlen sprachunabhängig (`,` getrennt, Dezimalpunkt), läuft ohne Display |
| Sprache (9.1–9.4) | ✅ Standard **Englisch**; Deutsch über *Ansicht → Sprache*, `--lang` oder `ACTPART_LANG` |
| Farbschema (9.5–9.7) | ✅ Hell/Dunkel/System (*Ansicht → Farbschema*, `theme.py`, ohne Zusatzpaket); eingebettete Diagramme folgen, gespeicherte Diagramme bleiben hell |
| Hilfe (10) | ✅ Kurzanleitung (F1, DE/EN), Dokumentation (lokales HTML, sonst online), Über (Version, Datenbank, Quellen, CIAAW, Lizenz, Projekt-Link) |
| HTML-Doku (11) | ✅ Sphinx + MyST + Furo, MathJax lokal (`tools/build_docs.py`, Bau mit `-W`), Abschnitte „Umsetzung im Programm“ (1.9), API-Referenz; HTML ins Wheel und ins Programmpaket, nicht ins Git |
| Programmpaket (12) | ✅ `build.py`: `ActivityPlanner-<version>-x86_64.AppImage` bzw. `…-windows-x64.zip` mit `ActivityPlanner.exe` + `actpart-cli.exe`; `--selftest` prüft auch Doku und Molmassen; GitHub Actions (ubuntu-22.04, windows-latest) |

Gleichzeitig behoben bzw. ergänzt:

* **Nuklidauswahl** (Rückmeldung 1.12.2026: unklar, wie man ein Nuklid aus der
  Datenbank für die Rechnung auswählt – Aufteilen und Zerfallsketten):
  gemeinsames Bedienelement `NuclidePicker` mit ✓/✗, Knopf „Auswählen …“
  (durchsuchbare Liste, „Übernehmen“/Doppelklick), Übernahme nach kurzer
  Tipppause; beim Rechnen wird immer das Nuklid im Feld verwendet bzw. eine
  klare Meldung gezeigt (vorher konnte die Kettenseite still mit der alten
  Kette rechnen).
* **Massen** (bisher zurückgestellt): `1 g`, `250 µg`, `1 mg/mL`,
  `10 GBq/mg`; Molmasse eigene Angabe oder aus NucDB 1.4 (Atommasse
  trägerfrei, CIAAW-Atomgewicht geträgert); Massen in Tabellen, CSV und
  Zerfallsketten (`--molmasse`).
* Eigene Einträge für zentrale Nuklide: Halbwertszeit, Molmasse und
  Zerfallswege (NucDB ≥ 1.2), gespeichert werden nur Abweichungen.
* Ketten enden an praktisch stabilen Gliedern (Bi-209, NucDB
  `PRACTICALLY_STABLE_S`).

## Offen

| Punkt | Anmerkung |
|---|---|
| Windows-Paket auf einem echten Windows ausprobieren | Bau und Selbsttest laufen über GitHub Actions; Bedienung (Fenster, Dunkelmodus, SmartScreen-Hinweis) noch nicht von Hand geprüft |
| Lizenztexte der mitgepackten Bibliotheken (TOOL-SPEC 12.3) | bisher nur die eigene `LICENSE` im Paket; numpy/matplotlib/Pillow (BSD/PSF-artig) ergänzen, z. B. über `--copy-metadata` |

## Zurückgestellt

Bewusst zurückgestellte Aufgaben. Sie werden nur angegangen, wenn sie
wirklich gebraucht werden.

| Punkt | Stand | Anmerkung |
|---|---|---|
| Englische Fassung der ausführlichen Dokumentation (`docs/Dokumentation.md`) | zurückgestellt (11.11.2026); bestätigt 30.11.2026: die ausführliche Doku bleibt deutsch (TOOL-SPEC 11.7) | Oberfläche, Kommandozeile, `README.en.md` und die Kurzanleitung im Programm sind bereits zweisprachig. Übersetzen nur bei echtem Bedarf. |
| macOS-Build (`.app`) | nicht vorgesehen | Einschätzung des Aufwands: [Build.md](Build.md#macos) |
| Zeitbestimmung mit teilweise abgetrennten Gliedern | Idee | z. B. „30 % des Radiums entfernt“; vorwärts geht es schon über „zusätzlich einzelne Töchter“ |
