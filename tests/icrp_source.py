"""Unabhängige Testdatenquelle: Zerfallsdaten aus ICRP-107 (Paket radioactivedecay).

Damit lässt sich die Numerik von :mod:`activity_partitioning.chains` mit genau
denselben Halbwertszeiten und Verzweigungen gegen ``radioactivedecay``
prüfen.  NucDB hat neuere Werte (DDEP/NUBASE2020), deshalb taugt sie dafür
nicht als Gegenstück.  :class:`DecayChain` erkennt die Quelle an der
fehlenden ``chain_data``-Methode und baut die Kette per Tiefensuche auf.
"""

import math

from activity_partitioning.nuclides import Nuclide


class IcrpSource:
    def __init__(self):
        import radioactivedecay as rd
        self._rd = rd
        self._cache = {}

    def __contains__(self, name):
        try:
            self._rd.Nuclide(name)
            return True
        except ValueError:
            return False

    def get(self, name):
        if name not in self._cache:
            source = self._rd.Nuclide(name)
            seconds = float(source.half_life("s"))
            if math.isinf(seconds):
                nuclide = Nuclide.stable_nuclide(source.nuclide)
            else:
                decays = tuple((d, float(f)) for d, f in
                               zip(source.progeny(), source.branching_fractions())
                               if d in self)                       # ohne "SF"
                nuclide = Nuclide(source.nuclide, seconds, "s", decays=decays)
            self._cache[name] = nuclide
        return self._cache[name]
