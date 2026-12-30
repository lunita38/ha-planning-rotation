import importlib.util, pathlib, re, sys
from datetime import date, time, timedelta
base = pathlib.Path(__file__).resolve().parents[1] / "custom_components/rotation"
def load(n):
    sp = importlib.util.spec_from_file_location(n, base / f"{n}.py"); m = importlib.util.module_from_spec(sp); sys.modules[n] = m; sp.loader.exec_module(m); return m
sa = load("saisie")
from types import SimpleNamespace as R
canon = lambda s: re.sub(r"[\s\-_.]", "", str(s).upper())
REGLES = {"SDN20H": R(cumulable=False, prenom=True), "CME": R(cumulable=True, prenom=False),
          "REU": R(cumulable=True, prenom=False), "CS": R(cumulable=False, prenom=False)}


def test_horaires_deduits():
    ev = [{"summary": "SDN 20h", "start": "2026-01-03T20:00:00+01:00", "end": "2026-01-04T08:00:00+01:00"},
          {"summary": "SDN 20h", "start": "2026-01-04T20:00:00+01:00", "end": "2026-01-05T08:00:00+01:00"},
          {"summary": "SDN 20h", "start": "2026-01-05T19:00:00+01:00", "end": "2026-01-06T08:00:00+01:00"}]
    assert sa.deduire_horaires(ev, "SDN20H", canon) == (time(20, 0), timedelta(hours=12))
    assert sa.deduire_horaires(ev, "CS", canon) is None


def test_un_code_par_jour_sauf_cumulables():
    assert sa.verifier_ajout(["CS"], "SDN 20h", REGLES, canon) is not None
    assert sa.verifier_ajout(["CS"], "CS", REGLES, canon) is not None
    assert sa.verifier_ajout(["SDN 20h"], "CME", REGLES, canon) is None
    assert sa.verifier_ajout(["CME"], "CS", REGLES, canon) is None
    assert sa.verifier_ajout([], "CS", REGLES, canon) is None


def test_prenom_manquant():
    assert sa.prenom_manquant(["SDN 20h"], [], REGLES, canon)
    assert not sa.prenom_manquant(["SDN 20h"], ["Eve"], REGLES, canon)
    assert not sa.prenom_manquant(["CS"], [], REGLES, canon)
