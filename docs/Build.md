# Ausführbare Datei bauen (Linux / Windows)

Aus dem Projekt lässt sich ein **Programmpaket** bauen, das ohne
installiertes Python läuft (TOOL-SPEC 12):

| System | Ergebnis | Stand |
|---|---|---|
| Linux (x86_64) | `dist/ActivityPlanner-<version>-x86_64.AppImage` | gebaut und getestet |
| Windows (x64) | `dist/ActivityPlanner-<version>-windows-x64.zip` | über GitHub Actions, **noch nicht auf einem echten Windows ausprobiert** |
| macOS | – | nicht vorgesehen, siehe [unten](#macos) |

Enthalten sind Programm, Übersetzungen, Icon, Kurzanleitung, die gebaute
HTML-Dokumentation (mit MathJax, offline), die NucDB-Daten und der
Lizenztext.

Die Datei startet ohne Argumente die Oberfläche; mit Argumenten arbeitet sie
wie die Kommandozeile, z. B.

```bash
./ActivityPlanner-2.1.0-x86_64.AppImage --lang en split -n P-32 -m "37 MBq" --interval "7 d" --count 4
```

Gebaut wird mit [PyInstaller](https://pyinstaller.org) über `build.py`.
Die Versionsnummer kommt aus `pyproject.toml` und steht im Dateinamen.

## Linux: AppImage

Einmalig:

```bash
.venv/bin/pip install -e ".[build,docs]"
```

`build.py` baut vorher die HTML-Dokumentation (`tools/build_docs.py`; beim
ersten Mal wird MathJax aus dem npm-Archiv geladen und die Prüfsumme
geprüft). Mit `--ohne-doku` wird die vorhandene Doku unverändert mitgepackt.

Dazu `appimagetool`: die Datei `appimagetool-x86_64.AppImage` von
<https://github.com/AppImage/appimagetool/releases> nach `packaging/` legen
und ausführbar machen (`chmod +x`). Alternativ findet `build.py` es im
`PATH` oder über die Umgebungsvariable `APPIMAGETOOL`. (Die Datei ist per
`.gitignore` vom Repository ausgenommen.)

Bauen:

```bash
.venv/bin/python build.py
```

Das dauert gut eine Minute. Am Ende startet `build.py` das fertige AppImage
mit `--selftest` (siehe unten). Ohne FUSE auf dem System entpackt sich
das AppImage dafür kurz selbst; beim Benutzen hilft dann
`APPIMAGE_EXTRACT_AND_RUN=1 ./ActivityPlanner-….AppImage`.

Das AppImage enthält Python, numpy, matplotlib und Tk und läuft auf
gängigen Distributionen, die nicht deutlich älter sind als das Build-System
(glibc). Für möglichst breite Verträglichkeit auf einer älteren Distribution
bauen.

## Windows: .exe

Unter Windows (PyInstaller baut nicht über Kreuz – am einfachsten über
GitHub Actions, siehe unten):

```bat
py -3 -m venv .venv
.venv\Scripts\pip install -e ".[build,docs]"
.venv\Scripts\python build.py
```

Ergebnis: `dist\ActivityPlanner-<version>-windows-x64.zip` mit einem Ordner,
darin zwei Programme, die sich dieselben Bibliotheken teilen:

| Datei | Zweck |
|---|---|
| `ActivityPlanner.exe` | Oberfläche, ohne Konsolenfenster |
| `actpart-cli.exe` | Kommandozeile für `cmd`/PowerShell (ohne Argumente öffnet auch sie die Oberfläche) |

Besonderheiten:

* Ordner entpacken und `ActivityPlanner.exe` starten (z. B. eine
  Verknüpfung auf den Desktop legen). Nicht einzeln aus dem Ordner kopieren
  – die Programme brauchen den Unterordner `_internal`.
* Beim ersten Start legt matplotlib einmalig seinen Schriftcache an; das
  dauert einige Sekunden.
* Die .exe ist nicht signiert. Windows SmartScreen zeigt deshalb beim ersten
  Start „Der Computer wurde durch Windows geschützt“ → *Weitere
  Informationen* → *Trotzdem ausführen*. Einzelne Virenscanner melden
  PyInstaller-Dateien gelegentlich fälschlich; abhilfe schafft nur eine
  Code-Signatur.
* Der Selbsttest am Ende von `build.py` (mit `actpart-cli.exe`) zeigt, ob
  alles Nötige im Paket gelandet ist.

## GitHub Actions

`.github/workflows/tests.yml` führt bei jedem Push die Tests aus und baut die
Dokumentation mit `-W`. `.github/workflows/build.yml` baut bei einem
Versions-Tag (`v2.1.0`) oder von Hand das AppImage (auf Ubuntu 22.04 –
ältere glibc, läuft damit auf mehr Distributionen) und das Windows-Zip
(windows-latest), jeweils mit Selbsttest, und hängt beide an das
GitHub-Release.

## Variante: Ordner statt einer Datei

```bash
.venv/bin/python build.py --ordner
```

baut unter Linux einen Ordner statt des AppImage und packt ihn zusätzlich als
`.tar.gz`. (Unter Windows entsteht immer ein Ordner.)

## Selbsttest

`build.py` ruft das fertige Programm mit `--selftest` auf (`--selbsttest`
geht auch). Geprüft wird ohne sichtbares Fenster, ob alles mitgepackt wurde:
Nukliddatenbank mit Molmassen, Übersetzungen, Icon, HTML-Dokumentation,
Rechenkern, Zerfallsketten, Diagramm (hell und dunkel), Tk-Anbindung von
matplotlib, Aufbau des Hauptfensters (nur wenn ein Bildschirm verfügbar ist)
und die Kommandozeile auf Deutsch und Englisch. Der Test lässt sich auch von
Hand aufrufen:

```bash
./ActivityPlanner-2.1.0-x86_64.AppImage --selftest
```

(Dieser Test hat beim ersten Build tatsächlich einen Fehler gefunden: ein
Modul, das matplotlibs Werkzeugleiste nur dynamisch lädt, fehlte – die
Oberfläche wäre beim Start abgestürzt.)

## Wo die gebaute Fassung ihre Dateien ablegt

| Was | Linux | Windows |
|---|---|---|
| Einstellungen (Sprache, Farbschema, gewählte Nukliddatenbank) | `~/.config/activity-partitioning/settings.json` | `%APPDATA%\activity-partitioning\settings.json` |
| eigene Nuklide (NucDB-Ergänzungsdatenbank, gemeinsam für alle Tools) | `~/.local/share/nucdb-user/` | `%LOCALAPPDATA%\nucdb-user\` |

Die Nukliddatenbank NucDB wird mit `--collect-data nucdb` in die gebaute
Datei gepackt; der Selbsttest prüft, dass alle 4454 Nuklide angekommen sind.
Eigene Einträge gehen nie in die gebaute Datei, sondern in die gemeinsame
Ergänzungsdatenbank (siehe Dokumentation, Abschnitt 6).

## Icon

Motiv: die Kernaufgabe des Programms – ein Vorrat, der zerfällt und
portionsweise entnommen wird (weiße Sägezahnkurve mit orangen Entnahmen),
dahinter die freie Zerfallskurve (gestrichelt), dazu das
Strahlenwarnzeichen als gelbe Plakette. Für 16–32 Pixel gibt es eine
vereinfachte Fassung ohne feine Linien.

![Icon](../packaging/activity-planner.png)

Erzeugt wird es reproduzierbar aus `packaging/make_icon.py` (SVG → PNG,
ICO mit den Größen 16–256 px, dazu das Fenster-Icon
`activity_partitioning/resources/icon.png`):

```bash
.venv/bin/python packaging/make_icon.py
```

Benötigt `rsvg-convert` (Paket `librsvg2-bin`) oder ImageMagick.

## macOS

Für macOS wird nichts gebaut. Zur Einschätzung, falls es doch einmal nötig
wird:

**Was technisch nötig wäre**

* **Ein Mac zum Bauen.** PyInstaller kann nicht für ein anderes System
  bauen; eine macOS-App entsteht nur auf macOS. (Ohne eigenen Mac ginge es
  über einen macOS-Runner bei GitHub Actions – getestet werden müsste aber
  trotzdem auf einem echten Mac.)
* **Zwei Prozessorfamilien.** Apple Silicon (arm64) und ältere Intel-Macs
  (x86_64) brauchen getrennte Builds; eine gemeinsame „universal2“-App ist
  mit numpy/matplotlib mühsam, weil deren vorkompilierte Pakete je
  Architektur getrennt sind.
* **Kleine Anpassungen im Code:** `build.py` um einen macOS-Zweig erweitern
  (`--windowed` erzeugt ein `.app`-Bündel, verpackt als `.dmg`), das Icon
  zusätzlich als `.icns` erzeugen (`iconutil`), Einstellungen nach
  `~/Library/Application Support` statt `~/.config` legen.
* **Tk auf macOS** funktioniert, hat aber Eigenheiten (Menü in der globalen
  Menüleiste, Darstellung im Dunkelmodus, Schriftgrößen auf Retina). Das
  muss man einmal durchsehen; mit dem Python von python.org ist Tk dabei,
  bei Homebrew braucht es `python-tk`.
* **Gatekeeper:** Eine nicht signierte App startet erst nach Rechtsklick →
  *Öffnen* (oder `xattr -dr com.apple.quarantine …`). Für eine Weitergabe
  ohne diese Hürde braucht es eine Mitgliedschaft im Apple Developer
  Program (99 USD/Jahr), Signatur mit „Developer ID“, Hardened Runtime und
  Notarisierung über `notarytool`.

**Aufwand (geschätzt)**

| Stufe | Aufwand |
|---|---|
| Unsignierte App für den Eigengebrauch, mit Mac vorhanden | ca. 1 Arbeitstag (Anpassungen, Build, Test der Oberfläche) |
| je weitere Architektur (Intel zusätzlich zu Apple Silicon) | ca. ½ Tag, braucht passende Hardware oder CI |
| Signiert und notarisiert zur Weitergabe | zusätzlich 1–2 Tage Einrichtung, dann Routine; laufende Kosten 99 USD/Jahr |

Bis dahin können Mac-Nutzer das Programm direkt mit Python verwenden – es
ist reines Python und läuft dort wie unter Linux:

```bash
python3 -m venv .venv && .venv/bin/pip install -e . && .venv/bin/actpart
```
