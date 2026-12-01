# Activity Planner

*[Deutsche Fassung](README.md)*

A tool for the radionuclide lab: split an available activity into several
portions and time points – taking into account the decay between the
withdrawals. With a graphical interface **and** a command line, in English
and German.

![Interface](docs/bilder/en_gui.png)

## What it does

| Task | Question | GUI | CLI command |
|---|---|---|---|
| Split equally | “37 MBq P-32 for 5 weeks – how much per session?” | Withdrawal plan | `split` |
| Runs | “How many lab sessions of 100 kBq does my S-35 last for?” | Runs | `runs` |
| Free plan | fixed and share withdrawals mixed, the remainder is reported | Withdrawal plan | `plan` |
| Requirement | “How much do I have to order for the plan to work out?” | Withdrawal plan | `required` |
| Decay | activity on a date / date on which X is left | Decay | `decay` |
| Decay chains | “1 GBq Mo-99 – how much Tc-99m after 6 h, 24 h, 3 d?” | page Decay chains | `chain`, `daughters` |
| Back-calculation | “Y-90 measured – how much Sr-90?” / “How long ago was the separation?” | page Decay chains | `back-calc` |
| Decay series | Th-232, U-238, U-235, Np-237 complete, including branches | page Decay chains | `chain`, `daughters` |
| Daughters per portion | “How much Y-90 is in each Sr-90 portion?” | Stock solution → Daughters | `--daughters` |

Amounts can be given as activity (Bq/Ci), number of particles, amount of
substance, **mass** (molar mass entered or taken from NucDB), or the
corresponding concentration, carrier-free or carrier-added; times as time spans or date/time. Pipetting volumes and
amounts per withdrawal, plots with secondary axes, CSV export, an
editable nuclide database and a light/dark colour scheme are included.

**Choosing a nuclide:** type its name into the field (`P-32`, `32p`,
`Tc-99m` – ✓ shows it was recognised) or use **“Choose …”** to pick it from
the searchable list of all nuclides (with half-life, decay mode and molar
mass).

## Installation

Python ≥ 3.11 with tkinter is required (on Linux possibly the package
`python3-tk`). The nuclide database **NucDB** (package `nucdb`, version 1.4)
is installed automatically from GitHub.

```bash
python3 -m venv .venv
```

```bash
.venv/bin/pip install -e ".[test]"
```

(On Windows: `.venv\Scripts\pip install -e ".[test]"`.)

## Start

```bash
.venv/bin/actpart
```

starts the graphical interface. With a command it works on the command
line:

```bash
.venv/bin/actpart split -n P-32 -m "37 MBq" -V "100 µL" --interval "7 d" --count 5 --plot plan.png
```

```bash
.venv/bin/actpart runs -n S-35 -m "5 MBq" --each "100 kBq" --interval "7 d"
```

```bash
.venv/bin/actpart daughters -n Mo-99 -m "1 GBq" --at "6 h" "24 h" "3 d"
```

```bash
.venv/bin/actpart back-calc -n U-238 --measured "Th-230=0.5 Bq" --parent "1 Bq" --separated Th --uncertainty 2
```

```bash
.venv/bin/actpart daughters -n U-238 -m "1 g" --at "1000 a"
```

`actpart --help` and `actpart COMMAND --help` show all options with examples.

![Back-calculation](docs/bilder/en_back_calc.png)

## Language

The program speaks German and English. The language is chosen

1. in the GUI via the menu **View → Sprache / Language** (remembered for
   the next start),
2. on the command line with `--lang en` / `--lang de`,
3. or via the environment variable `ACTPART_LANG`;

otherwise the program starts in **English**.

Commands and options are understood in **both** languages, whatever the
output language is: `actpart split --nuclide P-32` and
`actpart aufteilen --nuklid P-32` are the same.

**Numbers and dates.** English output uses a decimal point and ISO dates
(`2026-11-24 09:30`). On input, decimal point and comma are both accepted,
as are ISO and German dates (`24.11.2026`). To prevent errors by a factor of
1000, a number that looks like thousands grouping in the current language
(`1,500` in English, `1.500` in German) is rejected as ambiguous – please
write `1500` or `1.5`. CSV files always use `,` as separator and `.` as
decimal point, so that scripts can read them; only the column headings follow
the language.

## Standalone executable (Linux / Windows)

`python build.py` builds a package that runs without Python – an AppImage
on Linux, a zipped folder with `ActivityPlanner.exe` and `actpart-cli.exe` on
Windows (after `pip install -e ".[build,docs]"`). GitHub Actions builds both
for every version tag.
Details, including why there is no macOS build: [docs/Build.md](docs/Build.md)
(German).

## Documentation

The detailed documentation with all formulas is available in German:
[docs/Dokumentation.md](docs/Dokumentation.md); `python tools/build_docs.py`
turns it into offline HTML (with an API reference) that *Help →
Documentation* opens. The quick guide in the program (Help → Quick guide,
F1) is available in both languages.

## Tests

```bash
.venv/bin/python -m pytest
```

## Note

The program does not replace a measurement. Splitting uses the decay law
of a single nuclide without pipetting or adsorption losses; the decay chains
assume a closed system and state their assumptions with every result.
Nuclear data: NucDB (CC BY 4.0), based on DDEP (LNHB), ENSDF (IAEA
LiveChart), NUBASE2020 and AME2020. Program: GPL-3.0-or-later (see `LICENSE`).
