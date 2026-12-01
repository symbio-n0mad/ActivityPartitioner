# Aktivitäts-Planer – Dokumentation

1. [Grundidee und Formeln](#1-grundidee-und-formeln)
2. [Eingaben](#2-eingaben)
3. [Grafische Oberfläche](#3-grafische-oberfläche)
4. [Kommandozeile](#4-kommandozeile)
5. [Diagramm](#5-diagramm)
6. [Nukliddatenbank](#6-nukliddatenbank-nucdb)
7. [Verwendung als Python-Bibliothek](#7-verwendung-als-python-bibliothek)
8. [Grenzen des Modells](#8-grenzen-des-modells)
9. [Aufbau des Quelltexts](#9-aufbau-des-quelltexts)
10. [Zerfallsketten und radioaktive Gleichgewichte](#10-zerfallsketten-und-radioaktive-gleichgewichte)
11. [Töchter im Aufteilungsplan](#11-töchter-im-aufteilungsplan)
12. [Sprache (Deutsch / Englisch)](#12-sprache-deutsch--englisch)

---

## 1. Grundidee und Formeln

### 1.1 Zerfallsgesetz

Die Stammlösung hat zum **Referenzzeitpunkt** $t = 0$ die Aktivität $A_0$.
Danach gilt

$$A(t) = A_0\,e^{-\lambda t}, \qquad \lambda = \frac{\ln 2}{T_{1/2}}$$

Zeiten vor dem Referenzzeitpunkt sind negativ und ausdrücklich erlaubt
(typisch: Kalibrierdatum des Herstellers liegt in der Zukunft).

### 1.2 Entnahmen auf den Referenzzeitpunkt zurückrechnen

Wird zum Zeitpunkt $t_i$ die Aktivität $A_i$ entnommen, so entspricht das –
zurückgerechnet auf $t = 0$ – der Aktivität

$$a_i = A_i\,e^{\lambda t_i}$$

Diese referenzbezogenen Aktivitäten „zerfallen nicht mehr“ und dürfen einfach
addiert werden. Ein Plan ist genau dann durchführbar, wenn

$$\sum_i A_i\,e^{\lambda t_i} \;\le\; A_0$$

Der Vorrat zu einem beliebigen Zeitpunkt $t$ ist

$$A_\mathrm{Rest}(t) = \Bigl(A_0 - \sum_{t_i \le t} A_i\,e^{\lambda t_i}\Bigr)\,e^{-\lambda t}$$

### 1.3 Volumenanteile – man darf sofort aliquotieren

Der Quotient

$$f_i = \frac{A_i\,e^{\lambda t_i}}{A_0}$$

ist der Anteil der Stammlösung, den Entnahme $i$ verbraucht, und damit bei
bekanntem Vorratsvolumen $V_0$ das Pipettiervolumen $V_i = f_i\,V_0$.
$f_i$ hängt **nicht** davon ab, wann pipettiert wird: Man kann die Portionen
auch gleich am ersten Tag abfüllen und beschriften – jede hat an „ihrem“ Tag
die geplante Aktivität.

### 1.4 Gleichmäßige und gewichtete Aufteilung

Gegeben seien feste Entnahmen $A_i$ (Zeiten $t_i$), Anteils-Entnahmen mit
Gewichten $w_j$ (Zeiten $t_j$) und optional eine Reserve $R$, die zum
Zeitpunkt $t_R$ (Standard: letzte Entnahme) noch vorhanden sein soll. Jede
Anteils-Entnahme soll $w_j \cdot x$ erhalten. Aus der Bilanz

$$A_0 = \sum_i A_i\,e^{\lambda t_i} + x\sum_j w_j\,e^{\lambda t_j} + R\,e^{\lambda t_R}$$

folgt

$$x = \frac{A_0 - R\,e^{\lambda t_R} - \sum_i A_i\,e^{\lambda t_i}}{\sum_j w_j\,e^{\lambda t_j}}$$

Spezialfall „alles gleichmäßig“ (keine festen Entnahmen, alle $w_j = 1$):

$$A = \frac{A_0}{\sum_j e^{\lambda t_j}}$$

Die Gleichungen sind linear in $x$ und damit geschlossen lösbar – ein
numerischer Löser ist nicht nötig. Die Tests rechnen zur Kontrolle dieselbe
Aufgabe mit `scipy.optimize.brentq` und einer Schritt-für-Schritt-Simulation
nach.

### 1.5 Reichweite

Durchläufe bei $t_k = t_\mathrm{Start} + k\,\Delta t$ mit Bedarf $A$. Die
geometrische Reihe liefert

$$\sum_{k=0}^{n-1} A\,e^{\lambda(t_\mathrm{Start}+k\Delta t)}
= A\,e^{\lambda t_\mathrm{Start}}\,\frac{e^{\lambda n\Delta t}-1}{e^{\lambda\Delta t}-1} \le A_0$$

$$n = \left\lfloor \frac{1}{\lambda\Delta t}\,
\ln\!\Bigl(1+\frac{A_0\,(e^{\lambda\Delta t}-1)}{A\,e^{\lambda t_\mathrm{Start}}}\Bigr)\right\rfloor$$

Das Programm summiert schrittweise (gleiches Ergebnis), weil damit auch
wechselnde Aktivitäten („100; 50“ abwechselnd) und eine Reserve möglich sind.
Der unverbrauchte Rest wird ausgewiesen.

### 1.6 Bedarf (Rückwärtsrechnung)

Aktivität, die zum Referenzzeitpunkt vorhanden sein muss, damit ein Plan aus
festen Entnahmen genau aufgeht:

$$A_0 = \sum_i A_i\,e^{\lambda t_i} + R\,e^{\lambda t_R}$$

### 1.7 Stoffmengen, Teilchenzahlen, Träger

| Angabe | Umrechnung in $A_0$ |
|---|---|
| Aktivität | $A_0 = A$ |
| Aktivitätskonzentration | $A_0 = c_A\,V_0$ |
| Teilchenzahl (trägerfrei) | $A_0 = \lambda N$ |
| Stoffmenge (trägerfrei) | $A_0 = \lambda N_\mathrm{A}\,n$ |
| Stoffmenge (geträgert) | $A_0 = a_0\,n_\mathrm{gesamt}$ |
| Masse | wie Stoffmenge mit $n = m/M$ |
| Konzentration | wie oben mit $n = c\,V_0$ bzw. $n = \rho\,V_0/M$ |

* **Trägerfrei:** Die angegebene Stoffmenge sind ausschließlich radioaktive
  Atome. Die spezifische Aktivität ist das theoretische Maximum
  $a_\mathrm{max} = \lambda N_\mathrm{A}$ (z. B. P-32: ≈ 338 TBq/mmol).
* **Geträgert:** Die spezifische Aktivität $a_0$ (zum Referenzzeitpunkt) wird
  angegeben. Stoffmengen beziehen sich auf die **gesamte** Substanz; sie
  bleibt beim Zerfall konstant, $n_\mathrm{gesamt} = A_0 / a_0$. Die Stoffmenge
  je Entnahme ist $n_i = f_i\,n_\mathrm{gesamt}$. Werte über $a_\mathrm{max}$
  werden als Eingabefehler abgelehnt.

### 1.8 Massen und Molmasse

Massen (`1 g`, `250 µg`), Massenkonzentrationen (`1 mg/mL`) und spezifische
Aktivitäten je Masse (`10 GBq/mg`) werden über die Molmasse $M$ in
Stoffmengen umgerechnet:

$$n = \frac{m}{M},\qquad m_i = n_i\,M,\qquad a_\mathrm{mol} = a_\mathrm{Masse}\,M$$

Für die Masse je Entnahme gilt also $m_i = f_i\,m_0$ (geträgert, die Masse
bleibt konstant) bzw. $m(t) = m_0\,e^{-\lambda t}$ (trägerfrei, nur das
Radionuklid).

Woher $M$ kommt – in dieser Reihenfolge:

1. **eigene Angabe** (GUI: Feld „Molmasse“; CLI: `--molmasse "238,05 g/mol"`,
   eine bloße Zahl gilt als g/mol, `u`/`Da` sind ebenfalls erlaubt). Nötig,
   wenn der Träger eine Verbindung ist (z. B. Na₂HPO₄ statt Phosphor);
2. **trägerfrei:** die Atommasse des Nuklids aus NucDB (AME2020),
   $M = m_\mathrm{a}\cdot M_\mathrm{u}$ mit $M_\mathrm{u} \approx 1\,\mathrm{g/mol}$
   (CODATA-Wert aus `nucdb.physics`);
3. **geträgert:** das Standardatomgewicht des Elements (CIAAW/IUPAC) aus
   NucDB – der Träger hat die natürliche Isotopenzusammensetzung;
4. fehlen beide: die Massenzahl als Näherung (wird so ausgewiesen).

Die Zusammenfassung nennt Masse, Molmasse und deren Herkunft; die Tabelle
hat eine Spalte „Masse“.

### 1.9 Umsetzung im Programm

| Formel | Funktion |
|---|---|
| $A(t) = A_0\,e^{-\lambda t}$ (1.1) | `Stock.activity_at`, `Nuclide.decay_constant` |
| $a_i = A_i\,e^{\lambda t_i}$, $f_i$ (1.2, 1.3) | `core.solve_plan` (`Withdrawal.fraction`) |
| Aufteilung $x$ (1.4) | `core.solve_plan`, Sonderfall `core.split_equally` |
| Reichweite (1.5) | `core.max_runs` (schrittweise Summe) |
| Bedarf (1.6) | `core.required_activity` |
| Stoffmengen, Träger, Massen (1.7, 1.8) | `Stock.from_quantity`, `units.parse_quantity`, `units.parse_specific_activity`, `NuclideDB.molar_mass_for` |

Intern rechnet das Programm durchgehend in Bq, s, L, mol und g; umgerechnet
wird nur beim Einlesen (`units.parse_*`) und Ausgeben (`units.format_*`).
Die API-Referenz der HTML-Dokumentation zeigt Signaturen und Docstrings.

Konstanten: $1\,\mathrm{Ci} = 3{,}7\cdot10^{10}\,\mathrm{Bq}$,
$1\,\mathrm{dpm} = 1/60\,\mathrm{Bq}$,
$N_\mathrm{A} = 6{,}02214076\cdot10^{23}\,\mathrm{mol^{-1}}$,
$1\,\mathrm{a} = 365{,}2422\,\mathrm{d}$ (wie NucDB, Abschnitt 6).

---

## 2. Eingaben

### Mengen

| Art | Beispiele |
|---|---|
| Aktivität | `100 kBq`, `37 MBq`, `2,5 mCi`, `10 µCi` (auch `uCi`), `5000 dpm` |
| Aktivitätskonzentration | `370 kBq/µL`, `1 mCi/mL` |
| Stoffmenge / Teilchen | `3 pmol`, `1e12 Teilchen` |
| Masse | `1 g`, `250 µg`, `3 ng` (auch `ug`) |
| Konzentration | `2 nM`, `5 pmol/µL`, `1e9 Teilchen/mL`, `1 mg/mL` |
| spezifische Aktivität | `1,85 TBq/mmol`, `3000 Ci/mmol`, `10 GBq/mg`, `1 mCi/mg` |
| Molmasse | `238,05 g/mol`, `238,05` (= g/mol), `238,05 u` |
| Volumen | `250 µL`, `1 mL` |

Dezimalkomma und -punkt sind gleichwertig; `1e6` ist erlaubt.

### Zeitpunkte

| Form | Beispiele |
|---|---|
| Zeitspanne nach Referenz | `0`, `14 d`, `6 h`, `90 min`, `2 w`, `1 d 12 h`, `-3 d` |
| Datum (braucht Referenzdatum) | `24.11.2026`, `24.11.2026 09:30`, `2026-11-24 09:30` |

Zeiteinheiten: `s`, `min`, `h`, `d`, `w`, `a`. Ein Datum ohne Uhrzeit bedeutet
00:00 Uhr.

**Alle Entnahmeaktivitäten gelten zum jeweiligen Entnahmezeitpunkt**, nicht
zum Referenzzeitpunkt.

---

## 3. Grafische Oberfläche

Start: `actpart` oder `python -m activity_partitioning`.

![Oberfläche](bilder/gui.png)

**Nuklid wählen** (Stammlösung und Zerfallskette gleich). Drei Wege:

1. Namen eintippen – `P-32`, `p32`, `32P`, `Tc-99m`. Nach einer kurzen
   Tipppause, mit Enter oder beim Verlassen des Felds wird er übernommen und
   in die übliche Schreibweise gebracht.
2. Mit ↓ die Liste öffnen: ohne Eingabe die gebräuchlichen Labornuklide,
   sonst die Treffer zum getippten Text.
3. **„Auswählen …“** öffnet die durchsuchbare Nuklidliste mit Halbwertszeit,
   Zerfallsart, Molmasse, Töchtern und Quelle. Nuklid anklicken und
   „Übernehmen“ (oder Doppelklick bzw. Enter).

Neben dem Feld steht ✓, wenn der Text ein bekanntes Nuklid ist, sonst ✗
„unbekannt“. Gerechnet wird immer mit dem Nuklid, das im Feld steht; ist es
unbekannt, sagt die Statuszeile das, statt mit einem früheren Nuklid
weiterzurechnen.

**Links oben – Stammlösung.** Nuklid, Menge (Einheit und „gesamt / pro µL /
pro mL / pro L“; als Einheit auch eine Masse, z. B. µg), optional Volumen,
Träger, Molmasse, Referenzzeitpunkt. Das Feld „Molmasse“ darf leer bleiben;
daneben steht, welcher Wert dann gilt (Abschnitt 1.8). Unter den Feldern
zeigt eine Zeile sofort, wie die Eingabe verstanden wurde ($A_0$ in Bq und
Ci, Stoffmenge, Masse, Konzentration) – oder was fehlt.

**Reiter „Entnahmeplan / Aufteilen“.** Jede Zeile ist eine Entnahme:

* *Anteil (Gewicht)* – bekommt ihren Teil dessen, was nach den festen
  Entnahmen übrig ist. Lauter Anteile mit Gewicht 1 = gleichmäßige Aufteilung.
* *Feste Aktivität* – genau dieser Wert.

Zeile anklicken → Werte erscheinen in den Feldern → ändern → „Auswahl ändern“.
Bei Mehrfachauswahl (Strg/Umschalt) werden Art und Wert für alle gesetzt, die
Zeitpunkte bleiben. „Serie hinzufügen“ erzeugt regelmäßige Termine.
„Reserve am Ende“ hält eine Aktivität nach der letzten Entnahme zurück.
„Benötigte Ausgangsaktivität“ rechnet rückwärts und ignoriert dabei die
Mengenangabe der Stammlösung.

**Reiter „Reichweite“.** Bedarf je Durchlauf, erster Termin, Intervall;
optional Höchstzahl und Reserve. Mit „Ergebnis in Entnahmeplan übernehmen“
lassen sich die Termine anschließend einzeln nachbearbeiten.

**Reiter „Zerfall“.** Aktivität an einem Zeitpunkt, Zeitpunkt für eine
Zielaktivität, reine Zerfallskurve.

**Rechts – Ergebnis.** Zusammenfassung, Diagramm und Tabelle (Zeitpunkt,
entnommene Aktivität, Vorrat vorher/nachher, Anteil, Pipettiervolumen,
Stoffmenge, Status). Einheit (`Bq*`/`Ci*` = automatisches Präfix),
logarithmische Achse und Beschriftung sind umschaltbar. Reicht der Vorrat
nicht, werden die betroffenen Entnahmen rot als „NICHT GEDECKT“ markiert:
Entnahmen werden chronologisch bedient; ab der ersten, die nicht mehr gedeckt
ist, gelten alle späteren als offen.

**Menüs.** *Ansicht → Farbschema*: Hell, Dunkel oder System (folgt der
Einstellung des Betriebssystems); eingebettete Diagramme folgen dem Schema,
gespeicherte Diagramme sind immer hell. *Ansicht → Sprache / Language*
(Abschnitt 12). *Hilfe → Kurzanleitung* (F1), *Hilfe → Dokumentation*
(diese Dokumentation als HTML; ist sie nicht mitinstalliert, die
Online-Fassung) und *Hilfe → Über* (Version, Datenbank, Quellen, Lizenz).

---

## 4. Kommandozeile

```
actpart BEFEHL [Optionen]        (oder: python -m activity_partitioning BEFEHL ...)
```

Gemeinsame Optionen der Stammlösung:

| Option | Bedeutung |
|---|---|
| `-n`, `--nuklid` | Nuklid, z. B. `P-32` (auch `p32`, `32P`) |
| `-m`, `--menge` | Menge zum Referenzzeitpunkt (siehe Abschnitt 2) |
| `-V`, `--volumen` | Volumen der Stammlösung |
| `--spez-aktivitaet` | spezifische Aktivität (geträgert, auch je Masse); ohne: trägerfrei |
| `--molmasse` | Molmasse für Massenangaben (Standard: aus NucDB, Abschnitt 1.8) |
| `-r`, `--referenz` | Referenzdatum, auch `jetzt` oder `heute` |

Ausgabe: `-e/--einheit` (`Bq*`, `Ci*` oder feste Einheit), `--plot DATEI`
(png/pdf/svg), `--zeigen`, `--log`, `--csv DATEI`. Vorhandene Dateien
werden nur mit `--erzwingen` (`--force`) überschrieben.

Allgemein: `--version`, `--sprache de|en` (`--lang`).

### Beispiele

Gleichmäßig auf fünf wöchentliche Termine:

```bash
actpart aufteilen -n P-32 -m "37 MBq" -V "100 µL" --intervall "7 d" --anzahl 5
```

Gleichmäßig auf frei gewählte Termine, mit Diagramm:

```bash
actpart aufteilen -n S-35 -m "1 mCi" -r 01.11.2026 --zeiten 10.11.2026 "24.11.2026 14:00" 15.12.2026 --plot plan.png
```

Reichweite, 100 kBq pro Praktikum, wöchentlich ab dem 10.11.:

```bash
actpart reichweite -n S-35 -m "5 MBq" -r 01.11.2026 --start 10.11.2026 --je "100 kBq" --intervall "7 d"
```

Unterschiedliche Aktivitäten zu unterschiedlichen Zeiten, Rest anteilig:

```bash
actpart plan -n P-32 -m "37 MBq" --entnahme "0=5 MBq" "7 d=5 MBq" --anteil "14 d" "21 d=2" --reserve "100 kBq"
```

Wie viel bestellen?

```bash
actpart bedarf -n P-32 --intervall "7 d" --anzahl 6 --je "1 MBq"
```

Zerfall:

```bash
actpart zerfall -n P-32 -m "37 MBq" --nach "14 d" --bis "1 MBq"
```

Masse statt Aktivität – geträgertes P-32 mit 10 GBq/mg (Molmasse: Element
Phosphor aus NucDB):

```bash
actpart aufteilen -n P-32 -m "50 µg" --spez-aktivitaet "10 GBq/mg" --intervall "7 d" --anzahl 4
```

Exit-Codes: `0` in Ordnung, `1` Plan nicht vollständig gedeckt (nur `plan`),
`2` Eingabefehler (auch: Ausgabedatei vorhanden, ohne `--erzwingen`).

---

## 5. Diagramm

![Beispiel](bilder/beispiel_aufteilen.png)

* **blau** – Vorrat mit Entnahmen (Sägezahn)
* **grau gestrichelt** – Zerfall des unangetasteten Vorrats
* **orange** – Entnahmen: senkrechter Sprung am Vorrat, Raute in Höhe der
  entnommenen Aktivität mit Zahlenwert
* **rotes Kreuz** – gewünschte, aber nicht gedeckte Entnahme

Die zweiten Achsen zeigen dieselbe Größe in anderer Einheit: rechts Ci statt
Bq (oder umgekehrt), oben die Zeit in Halbwertszeiten (bei sehr kurzen
Zeiträumen stattdessen die Zeit seit dem Referenzzeitpunkt). Bei mehr als 14
Entnahmen werden nur die erste und letzte beschriftet.

---

## 6. Nukliddatenbank (NucDB)

Halbwertszeiten und Zerfallswege kommen aus **NucDB**, der gemeinsamen
Nukliddatenbank aller Labortools (Paket `nucdb`, Spezifikation 1.1, Projekt
`nc-database-editor`). Sie enthält alle 4454 Nuklide aus NUBASE2020/AME2020;
Zerfallsdaten stammen aus DDEP (wo evaluiert) bzw. ENSDF. Das Programm hat
seit Version 2.0 **keine eigene Datenbankdatei** mehr.

* **Zerfallswege** verwenden den *effektiven* Verzweigungsanteil von NucDB:
  Teilzweige zählen nicht doppelt, und Zweige in ein Tochter-Isomer sind
  bereits aufgeteilt (Mo-99 → Tc-99m 0,878 / Tc-99 0,122; Cs-137 → Ba-137m
  0,947).
* **Jahr** = 365,2422 d (tropisches Jahr, wie NUBASE2020 und DDEP). Die
  Zeiteinheiten kommen aus `nucdb.units`, damit alle Tools gleich rechnen.
* **Auswahl:** In GUI-Auswahlfeldern stehen ohne Eingabe die gebräuchlichen
  Labornuklide; Tippen filtert unter allen 2683 radioaktiven Nukliden mit
  T½ ≥ 1 s (`p32` → P-32, `Tc` → alle Tc-Isotope, Labornuklide und
  langlebige zuerst). Auf der Kommandozeile: `actpart nuklide`,
  `actpart nuklide --suche Tc`, `actpart nuklide --alle`.

### Welche Datenbank geladen wird

In dieser Reihenfolge (NucDB-Spezifikation 2):

1. der Ordner aus der Einstellung „Nukliddatenbank“ (GUI: *Datei →
   Nukliddatenbank wählen …*, zurück mit *… automatisch finden*), z. B. eine
   lokale Datenbank mit zusätzlichen Quellen;
2. der gemeinsame NucOffice-Ordner (`~/.local/share/nucoffice/data/nucdb/`
   bzw. `%LOCALAPPDATA%\NucOffice\data\nucdb\`), falls NucOffice eine
   neuere Datenbank dort abgelegt hat;
3. die Momentaufnahme im Paket `nucdb`.

*Hilfe → Über* und `actpart nuklide` zeigen, welche Datenbank geladen ist
(Ordner und Datenstand), und nennen die Quellen.

### Eigene Nuklide und Werte

Eigene Einträge gehen in die **gemeinsame Ergänzungsdatenbank** von NucDB
(`~/.local/share/nucdb-user/` bzw. `%LOCALAPPDATA%\nucdb-user\`). Sie gilt
für **alle** Programme, die NucDB benutzen – ein hier angelegtes Nuklid
erscheint auch in plotSPE. Die zentrale Datenbank wird nie verändert.

Im Dialog *Datei → Nukliddatenbank …* (beim Auswählen eines Nuklids über
„Eigene Einträge bearbeiten“ aufklappbar):

* **Eigenes Nuklid** (steht nicht in NucDB): Name, Halbwertszeit mit Einheit
  (`65,94 h`, `5,27 a`; auch eine Zerfallskonstante wie `2,9e-6 1/s`),
  Töchter mit Anteil (`Tc-99m: 0,8773; Tc-99: 0,1227`) oder „stabil“,
  optional die Molmasse. Alle Töchter müssen in der Datenbank stehen.
* **Zentrales Nuklid:** Gespeichert wird nur, was von den geltenden Werten
  abweicht – eigene Halbwertszeit, eigene Molmasse oder eigene Zerfallswege
  (diese ersetzen dann alle Zweige der zentralen Datenbank). Das gilt in
  allen Programmen, die NucDB benutzen.
* Vor jedem Schreiben fragt das Programm nach und zeigt, was gespeichert
  wird. Eigene Einträge sind in Listen und Anzeigen als „eigener Eintrag“
  gekennzeichnet und lassen sich wieder entfernen.
* Schreibt gerade ein anderes Programm, kommt die Bitte, es gleich noch
  einmal zu versuchen. Einträge anderer Programme übernimmt die GUI, sobald
  man ihr Fenster wieder aktiviert.

### Übernahme der früheren eigenen Datenbank

Hatte die gebaute Fassung (bis Version 1.4) eigene Nuklide gespeichert
(`~/.config/activity-partitioning/nuclides.json` bzw.
`%APPDATA%\activity-partitioning\nuclides.json`, oder eine Datei aus der
früheren Umgebungsvariablen `ACTPART_DB`), werden beim ersten Start alle
Nuklide daraus, die NucDB **nicht** kennt, in die Ergänzungsdatenbank
übernommen. Das Programm meldet, was übernommen wurde; die alte Datei wird in
`nuclides.json.migriert` umbenannt.

### Quellennennung

Die Daten stehen unter CC BY 4.0: *Nukliddaten: NucDB (CC BY 4.0), nach DDEP
(LNHB), ENSDF (IAEA LiveChart), NUBASE2020 und AME2020.* Die Quelle der
einzelnen Halbwertszeit (z. B. DDEP) steht in der GUI unter dem Nuklid und in
`actpart nuklide`.

---

## 7. Verwendung als Python-Bibliothek

```python
from activity_partitioning import NuclideDB, Stock, Request, solve_plan, max_runs
from activity_partitioning.units import TIME_UNITS, format_activity
from activity_partitioning.plotting import plot_plan

d = TIME_UNITS["d"]
s35 = NuclideDB().get("S-35")
stock = Stock.from_quantity(s35, "5 MBq", volume=500e-6)

runs = max_runs(stock, per_run=100e3, start=0, interval=7 * d)
print(runs.n_served, format_activity(runs.remaining_at(runs.end_time)))

plan = solve_plan(stock, [Request.fixed(0, 1e6), Request.share(30 * d), Request.share(60 * d)])
for w in plan.withdrawals:
    print(w.time / d, format_activity(w.activity), w.volume)

plot_plan(plan).savefig("plan.png", dpi=150)
```

Intern gilt durchgehend: Aktivität in Bq, Zeit in s (relativ zur Referenz),
Volumen in L, Stoffmenge in mol. Alle öffentlichen Funktionen und Klassen
haben Docstrings mit Formeln in LaTeX-Schreibweise (`.. math::`); daraus
entsteht die API-Referenz der HTML-Dokumentation (`tools/build_docs.py`).

---

## 8. Grenzen des Modells

* Beim **Aufteilen** (Abschnitte 1–5): ein einzelnes Nuklid, reiner
  exponentieller Zerfall; Tochternuklide (z. B. Y-90 aus Sr-90) werden dort
  nicht mitgeführt. Töchter berechnet der eigenständige Bereich
  „Zerfallsketten“ (Abschnitt 10).
* Keine Verluste: Totvolumen, Adsorption, Verdunstung, Pipettierfehler,
  Radiolyse. Im Zweifel eine Reserve einplanen.
* Die Stoffmenge geträgerten Materials wird als zeitlich konstant behandelt
  (der zerfallende Anteil ist gegenüber dem Träger vernachlässigbar).
* Zeitpunkte später als etwa 1000 Halbwertszeiten werden abgelehnt.
* Die Reichweitenrechnung bricht nach 100 000 Durchläufen ab (mit Hinweis).
* Datumsangaben sind lokale Zeiten ohne Zeitzonen-/Sommerzeitkorrektur.
* Rechenergebnisse ersetzen keine Aktivitätsmessung.

---

## 9. Aufbau des Quelltexts

| Datei | Inhalt |
|---|---|
| `units.py` | Konstanten, Einheiten, Parsen und Formatieren |
| `nuclides.py` | `Nuclide`, `NuclideDB` (Anbindung an NucDB, Molmassen, Ergänzungsdatenbank) |
| `core.py` | Rechenkern: `Stock`, `Request`, `solve_plan`, `split_equally`, `max_runs`, `required_activity` |
| `schedule.py` | Zeitpunkte (Datum/Zeitspanne), Serien |
| `report.py` | Tabelle, Zusammenfassung, CSV – gemeinsam für GUI und CLI |
| `plotting.py` | Diagramm |
| `chains.py` | Zerfallsketten: `DecayChain`, Gleichgewicht, Rückrechnung |
| `chain_report.py` | Textausgabe für Zerfallsketten |
| `cli.py`, `cli_chains.py` | Kommandozeile |
| `gui.py`, `gui_chains.py` | Oberfläche (zwei Seiten) |
| `gui_widgets.py`, `gui_nuclides.py` | Nuklidauswahl (Feld mit ✓/✗, Auswahldialog, eigene Einträge) |
| `theme.py` | Farbschema Hell/Dunkel/System |
| `docs.py` | Fundort der mitinstallierten HTML-Dokumentation |
| `i18n.py`, `i18n_keys.py`, `locales/en.json` | Mehrsprachigkeit (Abschnitt 12) |
| `cli_names.py` | zweisprachige Befehls- und Optionsnamen |
| `build.py`, `packaging/`, `selftest.py` | ausführbare Datei bauen ([Build.md](Build.md)) |
| `tests/` | 134 Tests (Formeln, Einheiten, Massen, Ketten und Reihen, CLI, Diagramm, GUI-Durchlauf, Paketbau) |
| `docs/conf.py`, `tools/build_docs.py` | HTML-Dokumentation (Sphinx) |

Die Oberflächen rechnen nichts selbst; GUI und CLI rufen denselben Rechenkern
und dieselben Ausgabefunktionen auf und liefern daher identische Zahlen.

---

## 10. Zerfallsketten und radioaktive Gleichgewichte

Eigenständiger Bereich (GUI-Seite „Zerfallsketten / Gleichgewicht“, CLI-Befehle
`kette`, `toechter`, `rueckrechnung`). Er ist unabhängig vom Aufteilen.

![Rückrechnung](bilder/kette_rueckwaerts.png)

### 10.1 Modell

Jedes Nuklid $i$ zerfällt mit $\lambda_i$ und geht mit dem Verzweigungsanteil
$b_{ik}$ in die Tochter $k$ über:

$$\frac{\mathrm{d}N_k}{\mathrm{d}t} = -\lambda_k N_k + \sum_{i\to k} b_{ik}\,\lambda_i N_i$$

Die Lösung ist für jedes Glied eine Summe von Exponentialfunktionen,

$$N_k(t) = \sum_j c_{kj}\,e^{-\lambda_j t},\qquad A_k(t) = \lambda_k N_k(t)$$

mit den rekursiv bestimmten Koeffizienten (verallgemeinerte Bateman-Lösung –
gilt auch für Verzweigungen und beliebige Anfangsmengen)

$$c_{kj} = \frac{\sum_{i\to k} b_{ik}\,\lambda_i\,c_{ij}}{\lambda_k-\lambda_j}\ (j\ne k),
\qquad c_{kk} = N_k(0) - \sum_{j\ne k} c_{kj}$$

**Numerik.** Stehen sehr unterschiedliche Halbwertszeiten in einer Kette
(Po-213: 4,2 µs neben Ac-225: 10 d), löschen sich die Terme in normaler
Gleitkommarechnung aus. Koeffizienten und Summen werden deshalb mit 120
Dezimalstellen gerechnet (`decimal`), erst das Ergebnis wird gerundet. Die
Tests rechnen 17 Ketten mit genau denselben Daten wie das unabhängige Paket
`radioactivedecay` (ICRP-107, eigene Testdatenquelle `tests/icrp_source.py`)
und vergleichen; die Ac-225-Kette und die vier großen Zerfallsreihen zusätzlich
mit dessen Hochpräzisionsmodus über die ganze Zeitskala von einer Minute bis
$10^9$ Jahre. Die Abweichung liegt unter $10^{-9}$.

**Rechenzeit.** Die Exponentialfunktionen $e^{-\lambda_j t}$ hängen nur von
der Kette und vom Zeitpunkt ab; sie werden einmal je Zeitpunkt berechnet und
von allen Gliedern und Lösungen geteilt. Terme mit $\lambda_j t > 2000$
($e^{-2000}\approx10^{-869}$) werden als null behandelt – die Koeffizienten
bleiben in allen Reihen unter $1{,}1\,N_0$, der Fehler liegt also weit unter
allem, was eine Gleitkommazahl darstellen kann. Damit braucht z. B. die
Einstellzeit des Gleichgewichts der U-238-Reihe rund 0,2 s.

### 10.2 Gleichgewicht

Ist die Mutter langlebiger als alle Glieder auf dem Weg zu einer Tochter $k$,
strebt das Aktivitätsverhältnis gegen einen festen Wert:

$$\frac{A_k}{A_1}\;\to\;r_k=\frac{\lambda_k\,c_{k1}}{\lambda_1\,c_{11}}$$

Für ein Mutter-Tochter-Paar ist das $r = b\,\lambda_2/(\lambda_2-\lambda_1)$
(transient; für $\lambda_1\ll\lambda_2$ säkular mit $r = b$). Beispiel
Mo-99/Tc-99m: $r = 0{,}965$. Ist ein Glied langlebiger als die Mutter (Tc-99
hinter Mo-99), gibt es dafür kein Gleichgewicht – es reichert sich an; das
Programm weist das aus. Als „eingestellt“ gilt das Gleichgewicht, wenn alle
Verhältnisse höchstens 1 % vom Grenzwert abweichen; die dafür nötige Zeit ab
reiner Mutter wird angegeben (`actpart kette -n Mo-99`).

### 10.3 Vorwärts: Töchter berechnen

Eingaben: Menge der Mutter zum Zeitpunkt 0 (Aktivität, Stoffmenge,
Teilchenzahl oder Masse), Anfangszustand der Töchter und die gewünschten
Zeitpunkte. Massen rechnet das Programm mit den Atommassen aus NucDB um
($N = m\,N_\mathrm{A}/M$); eigene Molmassen einzelner Glieder gibt man im
Feld „Molmassen“ bzw. mit `--molmasse U-238=238,05` an.

| Anfangszustand | Bedeutung |
|---|---|
| nur Mutter | frisch abgetrennt, alle Töchter null |
| Gleichgewicht | Töchter stehen bei $t=0$ im Gleichgewicht mit der Mutter |
| Gleichgewicht, außer abgetrennten Gliedern | wie oben, aber einzelne Glieder bei null – z. B. nach einer chemischen Trennung (GUI: Feld „außer“, CLI: `--abgetrennt`, siehe 10.4) |
| zusätzlich einzelne Töchter | ausdrücklich vorgegebene Mengen, z. B. Restaktivität nach unvollständiger Elution |

Ausgabe: Aktivitäten aller radioaktiven Glieder, Stoffmengen und Massen aller
Glieder (einschließlich stabiler Endprodukte) je Zeitpunkt, Diagramm, CSV.

**Diagramm langer Reihen.** Mehr als acht Kurven lassen sich nicht mehr
unterscheiden. Ohne Auswahl zeichnet das Programm daher die Mutter und die
sieben langlebigsten Töchter – sie bestimmen die Zeitskalen des Einwachsens
(U-238: U-234, Th-230, Ra-226, Pb-210, Po-210, Bi-210, Th-234). Die übrigen
Glieder werden in der Legende als „+ N weitere Glieder“ genannt und lassen sich
zuschalten (GUI: Menü „Glieder“, CLI: `--glieder … ` oder `--glieder alle`);
sie erscheinen dann gestrichelt bzw. gepunktet. Jedes Glied behält dabei seine
Farbe. Die Tabellen enthalten immer alle Glieder.

Mit **logarithmischer Zeitachse** (GUI: „log. Zeitachse“, CLI: `--log-zeit`)
sieht man das Einwachsen von Minuten bis Jahrmillionen in einem Bild; zusammen
mit der logarithmischen Aktivitätsachse wird das Einwachsen zur Geraden, deren
Steigung die Zahl der Zwischenglieder verrät.

![U-238-Reihe](bilder/reihe_u238.png)

```bash
actpart toechter -n Mo-99 -m "1 GBq" --nach "6 h" "24 h" "3 d" --plot kette.png
```

```bash
actpart toechter -n Sr-90 -m "37 kBq" --anfang gleichgewicht --nach "10 a"
```

```bash
actpart toechter -n U-238 -m "1 g" --nach "1000 a" "1e5 a" "1e6 a" --log --log-zeit --plot u238.png
```

### 10.4 Rückwärts: aus Messwerten

| Aufgabe | Gegeben | Ergebnis |
|---|---|---|
| Gleichgewicht liegt vor | ein Messwert eines Glieds | alle Glieder: $A_k = A_m\,r_k/r_m$; **keine** Zeit, nur Mindestalter |
| Verhältnis | Tochter und Mutter zur selben Zeit gemessen | vergangene Zeit, Mutter bei $t=0$, alle Glieder |
| Anfangsmenge | Tochter gemessen, Mutter bei $t=0$ bekannt | vergangene Zeit (meist **zwei** Lösungen), alle Glieder |

Die Zeit ergibt sich als Lösung von $A_k(t)/A_1(t) = r_\mathrm{mess}$ bzw.
$A_k(t) = A_\mathrm{mess}$. Die Gleichung wird numerisch gelöst (Raster über
alle Zeitskalen der Kette, dann Intervallhalbierung), weil sie mehrere
Lösungen haben kann.

**Unsicherheit.** Aus der relativen Messunsicherheit $u$ entsteht ein
Zeitbereich: Er reicht bis zu den nächsten Zeiten, zu denen die Rechnung den
Wert $\text{Messwert}\cdot(1\pm u)$ annimmt. Wird ein solcher Wert nie
erreicht, ist der Bereich nach dieser Seite offen („mindestens …“). Beim
Verhältnis werden die Unsicherheiten beider Messungen quadratisch addiert.

**Annahmen** – sie werden in der Oberfläche per Häkchen abgefragt (ohne
Bestätigung wird nicht gerechnet) und stehen in jeder Ausgabe:

* geschlossenes System: nichts entweicht (Edelgase!), wird abgetrennt
  (Elution) oder kommt hinzu;
* Zeitbestimmung: der gewählte Zustand zum Zeitpunkt 0 (siehe unten);
* Gleichgewichts-Rückrechnung: das Gleichgewicht ist eingestellt.

**Zustand zum Zeitpunkt 0 für die Zeitbestimmung:**

| Zustand | Wann | GUI / CLI |
|---|---|---|
| nur Mutter | frisch abgetrennte Mutter (Generator, Präparat) | Standard |
| Gleichgewicht, außer abgetrennten Gliedern | alte Probe, bei der zum Zeitpunkt 0 einzelne Elemente entfernt wurden (z. B. Thorium bei der Bildung eines Karbonats) | „Gleichgewicht, außer …“ / `--abgetrennt` |

Abgetrennte Glieder gibt man als Element (`Th` – alle Thorium-Isotope der
Kette, so wie eine chemische Trennung wirkt), als Nuklid (`Th-230; Ra-226`)
oder als `ab Th-230` (dieses Glied und alle Nachfolger) an. Alle anderen
Glieder starten im Gleichgewicht: $N_k(0) = r_k\,A_1(0)/\lambda_k$. Glieder
ohne Gleichgewicht (Tc-99 hinter Mo-99) müssen dabei ausdrücklich als
abgetrennt genannt werden.

Ändert sich das gemessene Verhältnis bei diesem Zustand über alle Zeiten um
weniger als die Messunsicherheit (z. B. U-234/U-238, wenn nur Thorium
abgetrennt war), bricht das Programm mit einer Erklärung ab – daraus lässt
sich keine Zeit gewinnen.

**Warnungen**, die das Programm ausgibt:

| Warnung | Bedeutung |
|---|---|
| mehrdeutig | mehrere Zeiten passen (Tochter steigt erst und fällt dann) |
| nach oben offen / Mindestalter | Messung innerhalb der Unsicherheit im Gleichgewicht |
| schlecht bestimmt | Zeitbereich größer als der Wert selbst |
| Annahme verletzt | Verhältnis bzw. Aktivität größer, als aus reiner Mutter entstehen kann |
| transientes Gleichgewicht | Werte gelten nur für den Messzeitpunkt, alles fällt mit der Mutter ab |
| Verzweigungsanteile < 100 % | ein Teil der Zerfälle führt aus der hinterlegten Kette heraus |

```bash
actpart rueckrechnung -n Sr-90 --gemessen "Y-90=12 kBq" --gleichgewicht --unsicherheit 3
```

```bash
actpart rueckrechnung -n Mo-99 --gemessen "Tc-99m=550 MBq" --mutter "900 MBq" --unsicherheit 5 --unsicherheit-mutter 5 --messzeit "10.11.2026 12:00"
```

```bash
actpart rueckrechnung -n Mo-99 --gemessen "Tc-99m=550 MBq" --mutter-anfang "1 GBq" --unsicherheit 5
```

**Beispiel Th-230/U-Datierung.** Bei der Bildung (Zeitpunkt 0) war Uran mit
U-234 im Gleichgewicht, Thorium wurde ausgeschlossen. Aus
$A(\text{Th-230})/A(\text{U-238}) = 0{,}5$:

```bash
actpart rueckrechnung -n U-238 --gemessen "Th-230=0,5 Bq" --mutter "1 Bq" --abgetrennt Th --unsicherheit 2 --log-zeit --plot alter.png
```

Ergebnis 75,37 ka (73,2 … 77,6 ka); die Lehrbuchnäherung
$t = -\ln(1-0{,}5)/\lambda_{230}$ gibt 75,38 ka, die Differenz ist der
kleine Einfluss von U-238-Zerfall und transientem U-234-Gleichgewicht.
Mit dem Zustand „nur Mutter“ (U-234 = 0) käme fälschlich 365 ka heraus –
der Anfangszustand ist entscheidend und wird deshalb ausdrücklich abgefragt.
Ebenso falsch wäre es, die Kette ab U-234 zu rechnen: Dann zerfällt U-234 im
Modell ungestützt (66,8 ka).

![Th-230/U-Datierung](bilder/datierung_th230.png)

Exit-Code `1`, wenn es keine Lösung gibt.

### 10.5 Ketten aus NucDB

Jedes radioaktive Nuklid der Nukliddatenbank kann Mutter einer Kette sein.
Die Kette baut NucDB (`db.chain`, Zweige mit effektivem Anteil ≥ 10⁻⁶), bis
zu stabilen Endprodukten. Beispiele für die vier Zerfallsreihen (Datenstand
2026.11):

| Reihe | Mutter | Glieder (radioaktiv) | Ende | Gleichgewicht nach (1 %) |
|---|---|---|---|---|
| Thorium (4n) | Th-232 | 11 | Pb-208 | ≈ 42 a |
| Uran-Radium (4n+2) | U-238 | 19 | Pb-206 | ≈ 1,76 Ma |
| Uran-Actinium (4n+3) | U-235 | 18 | Pb-207 | ≈ 217 ka |
| Neptunium (4n+1) | Np-237 | 14 | Bi-209 | ≈ 1,15 Ma |

Zu den Daten:

* NucDB führt **Bi-209** korrekt als radioaktiv (T½ ≈ 2·10¹⁹ a). In Ketten
  gilt ein Glied mit T½ über 10¹⁵ a (NucDB `PRACTICALLY_STABLE_S`) als
  *praktisch stabil* und beendet die Kette; die
  Ausgabe vermerkt das („praktisch stabil (T½ = …)“). Die Neptunium-Reihe
  und z. B. die Ac-225-Kette enden deshalb wie in Tabellenwerken bei Bi-209.
  Als einzelnes Nuklid (Aufteilen, Zerfall) bleibt Bi-209 radioaktiv.
* Kleine Zweige ab 10⁻⁶ sind enthalten (z. B. At-217 → Rn-217); Ketten haben
  deshalb teils mehr Glieder als in Tabellenwerken.
* Fehlt eine Tochter in der Datenbank oder ist der Zerfall eines Glieds
  unbekannt, zeigt das Programm einen Hinweis; der Zweig wird nicht
  stillschweigend als stabil behandelt.
* Halbwertszeiten können von älteren Tabellen abweichen (neuere
  Evaluationen, z. B. Th-229 7932 a statt 7340 a); maßgeblich ist der
  angezeigte Datenstand.

Eigene Nuklide mit eigenen Zerfallswegen legt man über die
Ergänzungsdatenbank an (Abschnitt 6).

### 10.6 Grenzen und Ausblick

* Alle Rechnungen setzen ein geschlossenes System voraus.
* Die Unsicherheit berücksichtigt nur die Messwerte, nicht die der
  Halbwertszeiten und Verzweigungsanteile.
* Die Vorwärtsrechnung beginnt bei $t = 0$; Zeiten davor sind nicht definiert.
* Im Diagramm überdecken sich Glieder im Gleichgewicht (gleiche Aktivität,
  z. B. Ra-228 und Ac-228); das ist Physik, die Tabelle zeigt alle Werte.
* Anfangszustände für die Zeitbestimmung sind „nur Mutter“ und
  „Gleichgewicht außer abgetrennten Gliedern“; teilweise abgetrennte Glieder
  (z. B. 30 % des Radiums entfernt) lassen sich nur vorwärts über
  „zusätzlich einzelne Töchter“ rechnen.

---

## 11. Töchter im Aufteilungsplan

Teilt man ein Nuklid mit hinterlegter Zerfallskette auf (Sr-90, Mo-99,
Ra-226, Th-228 …), weist das Programm auf Wunsch aus, welche Töchter jede
Portion zum Entnahmezeitpunkt mitbringt.

* GUI: Stammlösung → **Töchter** → „ausweisen – Referenz: nur Mutter“ bzw.
  „… Gleichgewicht“; Ergebnis im Reiter **Töchter**. Für Nuklide ohne Kette
  ist die Auswahl gesperrt.
* CLI: `--toechter nur-mutter` bzw. `--toechter gleichgewicht` bei
  `aufteilen`, `reichweite`, `plan` und `bedarf`.

![Töchter je Portion](bilder/toechter_je_portion.png)

**Rechnung.** Der Plan teilt wie bisher die Mutter auf. Bei homogener Lösung
nimmt jede Entnahme von *jedem* Glied denselben Anteil $f_i$ mit wie vom
Volumen. Der Vorrat wird dadurch nur maßstäblich kleiner, deshalb gilt exakt

$$A_{k,i} = f_i\,A_k^\mathrm{Vorrat}(t_i)$$

mit der Aktivität $A_k^\mathrm{Vorrat}(t)$ des unangetasteten Vorrats aus
Abschnitt 10. Die Zeile „Rest“ ist der Vorrat nach der letzten Entnahme,
$(1-\sum_i f_i)\,A_k^\mathrm{Vorrat}(t_\mathrm{letzte})$. Glieder, deren
Aktivität überall unter $10^{-6}$ der Mutter bleibt (Tc-99 hinter Mo-99),
werden nicht als Spalte gezeigt, aber genannt.

**Annahmen** (stehen bei jedem Ergebnis): geschlossenes System seit dem
Referenzzeitpunkt; gewählter Zustand der Töchter zum Referenzzeitpunkt;
homogene Lösung – keine Adsorption an Gefäßwänden, keine Fällung, kein
Ausgasen (Radon!). Gerade Tochterelemente in Spurenmengen (Y-90, Pb-210)
adsorbieren leicht; im Zweifel messen.

```bash
actpart aufteilen -n Sr-90 -m "37 kBq" -V "1 mL" --intervall "30 d" --anzahl 4 --toechter gleichgewicht
```

```bash
actpart plan -n Mo-99 -m "10 GBq" --entnahme "0=2 GBq" "1 d=2 GBq" --anteil "2 d" "3 d" --toechter nur-mutter
```

Entnahmen vor dem Referenzzeitpunkt sind dabei nicht möglich, weil der
Zustand der Töchter zum Referenzzeitpunkt vorgegeben wird.

---

## 12. Sprache (Deutsch / Englisch)

Oberfläche, Kommandozeile, Tabellen, Diagramme, Fehlermeldungen,
Warnungen und Annahmen gibt es auf Deutsch und Englisch.

![Englische Oberfläche](bilder/en_gui.png)

### Sprache wählen

In dieser Reihenfolge:

1. GUI: Menü **Sprache / Language** – das Fenster wird in der neuen Sprache
   neu aufgebaut (Eingaben gehen dabei verloren, deshalb wird nachgefragt);
   die Wahl wird gespeichert (Linux: `~/.config/activity-partitioning/settings.json`,
   Windows: `%APPDATA%\activity-partitioning\settings.json`).
   Kommandozeile: `--sprache de|en` (englisch `--lang`).
2. Umgebungsvariable `ACTPART_LANG=de` bzw. `en`.
3. Gespeicherte Einstellung der GUI.
4. Sonst **Englisch** (Vorgabe für alle Labortools) – auch auf einem
   deutschen System; Deutsch wählt man einmal im Menü, die Wahl bleibt.

### Kommandozeile

Die Hilfe zeigt Befehle und Optionen in der eingestellten Sprache, verstanden
werden aber immer **beide** Schreibweisen:

| Deutsch | Englisch |
|---|---|
| `nuklide`, `zerfall`, `aufteilen`, `reichweite`, `plan`, `bedarf` | `nuclides`, `decay`, `split`, `runs`, `plan`, `required` |
| `kette`, `toechter`, `rueckrechnung`, `gui` | `chain`, `daughters`, `back-calc`, `gui` |
| `--nuklid`, `--menge`, `--volumen`, `--referenz` | `--nuclide`, `--amount`, `--volume`, `--reference` |
| `--intervall`, `--anzahl`, `--zeiten`, `--je` | `--interval`, `--count`, `--times`, `--each` |
| `--entnahme`, `--anteil`, `--einheit`, `--zeigen` | `--withdraw`, `--share`, `--unit`, `--show` |
| `--nach`, `--bis`, `--toechter`, `--spez-aktivitaet` | `--at`, `--until`, `--daughters`, `--specific-activity` |
| `--molmasse`, `--erzwingen`, `--sprache` | `--molar-mass`, `--force`, `--lang` |
| `--anfang`, `--abgetrennt`, `--tochter`, `--glieder`, `--log-zeit` | `--initial`, `--separated`, `--daughter`, `--members`, `--log-time` |
| `--gemessen`, `--unsicherheit`, `--gleichgewicht`, `--messzeit` | `--measured`, `--uncertainty`, `--equilibrium`, `--measured-at` |
| `--mutter`, `--mutter-anfang`, `--unsicherheit-mutter` | `--parent`, `--parent-initial`, `--parent-uncertainty` |
| Werte: `nur-mutter`, `gleichgewicht`, `alle`, `ab Th-230`, `jetzt`, `Teilchen` | `parent-only`, `equilibrium`, `all`, `from Th-230`, `now`, `particles` |

Die vollständige englische Fassung der Bedienung steht in
[README.en.md](https://github.com/symbio-n0mad/ActivityPartitioner/blob/main/README.en.md).

### Zahlen, Datum, CSV

| | Deutsch | Englisch |
|---|---|---|
| Dezimalzeichen in Ausgaben | `2,5` | `2.5` |
| Datum in Ausgaben | `24.11.2026 09:30` | `2026-11-24 09:30` |
| CSV | `,` getrennt, Dezimalpunkt (Überschriften deutsch) | `,` getrennt, Dezimalpunkt |

Bei der **Eingabe** sind in beiden Sprachen Komma und Punkt als
Dezimalzeichen erlaubt, ebenso ISO- und deutsche Datumsangaben. Eine
Ausnahme schützt vor Fehlern um den Faktor 1000: Sieht eine Zahl wie eine
Tausendergruppierung im Trennzeichen der eingestellten Sprache aus
(deutsch `1.500`, englisch `1,500`), lehnt das Programm sie als mehrdeutig
ab und schlägt `1500` bzw. `1,5`/`1.5` vor.

### Übersetzungen pflegen

Der Quelltext ist deutsch; jeder sichtbare Text läuft durch `tr("…")`
(Texte auf Modulebene werden mit `N_("…")` markiert und erst bei der
Anzeige übersetzt). Die englischen Texte stehen in
`activity_partitioning/locales/en.json` (deutscher Text → englischer Text,
Platzhalter wie `{name}` müssen erhalten bleiben). Fehlende oder verwaiste
Einträge listet

```bash
.venv/bin/python -m activity_partitioning.i18n_keys en
```

und `tests/test_i18n.py` prüft, dass der Katalog vollständig ist, die
Platzhalter stimmen und in englischen Ausgaben aller Befehle kein deutscher
Text übrig bleibt. Fehlt eine Übersetzung, erscheint der deutsche Text –
das Programm bleibt bedienbar. Eine weitere Sprache braucht eine Datei
`locales/<kürzel>.json` und einen Eintrag in `i18n.LANGUAGES`.

Nicht übersetzt sind die Notizen in der Nukliddatenbank (Daten) und diese
ausführliche Dokumentation.
