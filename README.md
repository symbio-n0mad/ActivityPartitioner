# Aktivitäts-Planer

*[English version](README.en.md)*

Werkzeug für das Radionuklidlabor: eine vorhandene Aktivität auf mehrere
Portionen und Zeitpunkte aufteilen – unter Berücksichtigung des Zerfalls
zwischen den Entnahmen. Mit grafischer Oberfläche **und** Kommandozeile,
auf Deutsch und Englisch.

![Oberfläche](docs/bilder/gui.png)

## Was es kann

| Aufgabe | Frage | GUI-Reiter | CLI-Befehl |
|---|---|---|---|
| Gleichmäßig aufteilen | „37 MBq P-32 für 5 Wochen – wie viel pro Termin?“ | Entnahmeplan | `aufteilen` |
| Reichweite | „Für wie viele Praktika à 100 kBq reicht mein S-35?“ | Reichweite | `reichweite` |
| Freier Plan | feste und anteilige Entnahmen gemischt, Rest wird ausgewiesen | Entnahmeplan | `plan` |
| Bedarf | „Wie viel muss ich bestellen, damit der Plan aufgeht?“ | Entnahmeplan | `bedarf` |
| Zerfall | Aktivität an einem Datum / Datum, an dem X übrig ist | Zerfall | `zerfall` |
| Zerfallsketten | „1 GBq Mo-99 – wie viel Tc-99m nach 6 h, 24 h, 3 d?“ | Seite Zerfallsketten | `kette`, `toechter` |
| Rückrechnung | „Y-90 gemessen – wie viel Sr-90?“ / „Wie lange ist die Abtrennung her?“ | Seite Zerfallsketten | `rueckrechnung` |
| Zerfallsreihen | Th-232, U-238, U-235, Np-237 vollständig, inkl. Verzweigungen | Seite Zerfallsketten | `kette`, `toechter` |
| Töchter je Portion | „Wie viel Y-90 steckt in jeder Sr-90-Portion?“ | Stammlösung → Töchter | `--toechter` |

Dazu: Mengenangabe als Aktivität (Bq/Ci), Teilchenzahl, Stoffmenge, **Masse**
(Molmasse eigene Angabe oder aus NucDB) oder als jeweilige Konzentration,
trägerfrei oder geträgert; Zeitpunkte als Zeitspanne
oder Datum/Uhrzeit; Pipettiervolumina und Stoffmengen je Entnahme; Diagramm
mit Zerfallskurve, Entnahmen und Zweitachsen; CSV-Export; pflegbare
Nukliddatenbank; helles und dunkles Farbschema.

**Nuklid wählen:** Namen ins Feld tippen (`P-32`, `32p`, `Tc-99m` – ✓
zeigt, dass er erkannt ist) oder über **„Auswählen …“** aus der
durchsuchbaren Liste aller Nuklide (mit Halbwertszeit, Zerfallsart und
Molmasse) übernehmen.

## Installation

Benötigt wird Python ≥ 3.11 mit tkinter (bei Linux ggf. Paket `python3-tk`).
Die Nukliddatenbank **NucDB** (Paket `nucdb`, Version 1.4) wird dabei
automatisch von GitHub installiert:

```bash
python3 -m venv .venv
```

```bash
.venv/bin/pip install -e ".[test]"
```

Wer an NucDB mitentwickelt, installiert sie danach lokal darüber:
`.venv/bin/pip install -e /pfad/zu/nc-database-editor`.

(Unter Windows: `.venv\Scripts\pip install -e ".[test]"`.)

## Start

```bash
.venv/bin/actpart
```

startet die Oberfläche (gleichwertig: `python -m activity_partitioning`).
Mit einem Befehl dahinter arbeitet das Programm auf der Kommandozeile:

```bash
.venv/bin/actpart aufteilen -n P-32 -m "37 MBq" -V "100 µL" --intervall "7 d" --anzahl 5 --plot plan.png
```

```bash
.venv/bin/actpart reichweite -n S-35 -m "5 MBq" --je "100 kBq" --intervall "7 d"
```

```bash
.venv/bin/actpart plan -n P-32 -m "1 mCi" -r "10.11.2026 12:00" --entnahme "12.11.2026 09:00=5 MBq" --anteil "19.11.2026" "26.11.2026=2"
```

```bash
.venv/bin/actpart toechter -n Mo-99 -m "1 GBq" --nach "6 h" "24 h" "3 d"
```

```bash
.venv/bin/actpart rueckrechnung -n Mo-99 --gemessen "Tc-99m=550 MBq" --mutter "900 MBq" --unsicherheit 5
```

```bash
.venv/bin/actpart toechter -n U-238 -m "1 g" --nach "1000 a"
```

`actpart --help` und `actpart BEFEHL --help` zeigen alle Optionen.

![Beispiel](docs/bilder/beispiel_aufteilen.png)

## Sprache / Language

Oberfläche und Kommandozeile gibt es auf Deutsch und Englisch: in der GUI
über das Menü **Ansicht → Sprache / Language** (wird gespeichert), auf der
Kommandozeile mit `--sprache de|en` bzw. `--lang de|en`; ohne Wahl
**Englisch**. Befehle und Optionen werden in beiden Sprachen verstanden
(`aufteilen --nuklid` = `split --nuclide`). Details: Abschnitt 12 der
Dokumentation.

## Ausführbare Datei (Linux / Windows)

Aus dem Projekt lässt sich ein Programmpaket bauen, das ohne Python läuft
– unter Linux ein AppImage, unter Windows ein Ordner (Zip) mit
`ActivityPlanner.exe` und `actpart-cli.exe`:

```bash
.venv/bin/pip install -e ".[build,docs]"
```

```bash
.venv/bin/python build.py
```

Ergebnis: `dist/ActivityPlanner-<version>-x86_64.AppImage` bzw.
`dist\ActivityPlanner-<version>-windows-x64.zip`. Bei einem Versions-Tag baut
GitHub Actions beides. Voraussetzungen, Windows-Hinweise,
Selbsttest, Icon und eine Einschätzung zu macOS: [docs/Build.md](docs/Build.md).

## Dokumentation

Die ausführliche Beschreibung mit allen Formeln steht in
[docs/Dokumentation.md](docs/Dokumentation.md). Als HTML (mit API-Referenz,
offline lesbar) baut sie

```bash
.venv/bin/pip install -e ".[docs]" && .venv/bin/python tools/build_docs.py
```

– danach öffnet *Hilfe → Dokumentation* (F1: Kurzanleitung) die lokale Fassung.

## Tests

```bash
.venv/bin/python -m pytest
```

## Hinweis

Das Programm ersetzt keine Messung. Das Aufteilen rechnet mit dem
Zerfallsgesetz eines einzelnen Nuklids ohne Pipettier- oder
Adsorptionsverluste; die Zerfallsketten setzen ein geschlossenes System
voraus und geben ihre Annahmen bei jedem Ergebnis mit aus.

Nukliddaten: NucDB (CC BY 4.0), nach DDEP (LNHB), ENSDF (IAEA LiveChart),
NUBASE2020 und AME2020. Programm: GPL-3.0-or-later (siehe `LICENSE`).
