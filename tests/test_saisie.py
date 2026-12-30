import importlib.util, pathlib, re, sys
from datetime import date, time, timedelta
base = pathlib.Path(__file__).resolve().parents[1] / "custom_components/rotation"
def load(n):
    sp = importlib.util.spec_from_file_location(n, base / f"{n}.py"); m = importlib.util.module_from_spec(sp); sys.modules[n] = m; sp.loader.exec_module(m); return m
load("recopie")
sa = load("saisie")
from types import SimpleNamespace as R
canon = lambda s: re.sub(r"[\s\-_.]", "", str(s).upper())
REGLES = {"NUIT20H": R(cumulable=False, prenom=True), "FORFAIT": R(cumulable=True, prenom=False),
          "REUNION": R(cumulable=True, prenom=False), "CS": R(cumulable=False, prenom=False)}


def test_horaires_deduits():
    ev = [{"summary": "NUIT 20h", "start": "2026-01-03T20:00:00+01:00", "end": "2026-01-04T08:00:00+01:00"},
          {"summary": "NUIT 20h", "start": "2026-01-04T20:00:00+01:00", "end": "2026-01-05T08:00:00+01:00"},
          {"summary": "NUIT 20h", "start": "2026-01-05T19:00:00+01:00", "end": "2026-01-06T08:00:00+01:00"}]
    assert sa.deduire_horaires(ev, "NUIT20H", canon) == (time(20, 0), timedelta(hours=12))
    assert sa.deduire_horaires(ev, "CS", canon) is None


def test_un_code_par_jour_sauf_cumulables():
    assert sa.verifier_ajout(["CS"], "NUIT 20h", REGLES, canon) is not None
    assert sa.verifier_ajout(["CS"], "CS", REGLES, canon) is not None
    assert sa.verifier_ajout(["NUIT 20h"], "FORFAIT", REGLES, canon) is None
    assert sa.verifier_ajout(["FORFAIT"], "CS", REGLES, canon) is None
    assert sa.verifier_ajout([], "CS", REGLES, canon) is None


def test_prenom_manquant():
    assert sa.prenom_manquant(["NUIT 20h"], [], REGLES, canon)
    assert not sa.prenom_manquant(["NUIT 20h"], ["Prénom"], REGLES, canon)
    assert not sa.prenom_manquant(["CS"], [], REGLES, canon)


def test_jours_prenom_manquant():
    regles = {"NUIT20H": R(cumulable=False, prenom=True), "CS": R(cumulable=False, prenom=False)}
    pour = lambda t: regles.get(canon(t))
    evs = [{"summary": "NUIT 20h", "start": "2026-01-03T20:00:00+01:00", "end": "2026-01-04T08:00:00+01:00"},
           {"summary": "NUIT 20h", "start": "2026-01-05T20:00:00+01:00", "end": "2026-01-06T08:00:00+01:00"},
           {"summary": "Prénom", "start": "2026-01-05", "end": "2026-01-06"},
           {"summary": "CS", "start": "2026-01-07", "end": "2026-01-08"}]
    assert sa.jours_prenom_manquant(evs, pour, canon) == ["2026-01-03"]


def test_horaires_regle():
    f = sa.horaires_regle
    assert f(None)[0] == "deduit"
    assert f(R(journee=False, debut="", fin=""))[0] == "deduit"
    assert f(R(journee=True, debut="20:00", fin="08:00"))[0] == "journee"
    assert f(R(journee=False, debut="20:00", fin="08:00")) == ("fixe", time(20, 0), time(8, 0))
    assert f(R(journee=False, debut="20:00", fin=""))[0] == "deduit"  # début seul : on déduit
