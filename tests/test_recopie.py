import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import importlib.util
spec = importlib.util.spec_from_file_location("recopie", pathlib.Path(__file__).resolve().parents[1] / "custom_components/rotation/recopie.py")
r = importlib.util.module_from_spec(spec); spec.loader.exec_module(r)


def ev(s, a, b, **k):
    return {"summary": s, "start": a, "end": b, **k}


def test_journee_entiere_minuit_minuit_egale_vraie_journee():
    src = [ev("Prénom", "2026-01-03T00:00:00+01:00", "2026-01-04T00:00:00+01:00")]
    dst = [ev("Prénom", "2026-01-03", "2026-01-04")]
    p = r.plan(src, dst)
    assert p["a_creer"] == [] and p["deja_present"] == 1


def test_manquant_cree_et_rejouable():
    src = [ev("NUIT 20h", "2026-01-03T20:00:00+01:00", "2026-01-04T08:00:00+01:00")]
    p = r.plan(src, [])
    assert len(p["a_creer"]) == 1
    p2 = r.plan(src, [src[0]])
    assert p2["a_creer"] == []


def test_dn_apres_nuit_un_seul_de_3h():
    nuit = ev("NUIT 20h", "2026-01-04T20:00:00+01:00", "2026-01-05T08:00:00+01:00")
    src = [nuit,
           ev("SUITE", "2026-01-05T09:00:00+01:00", "2026-01-05T10:00:00+01:00"),
           ev("SUITE", "2026-01-05T10:00:00+01:00", "2026-01-05T13:00:00+01:00"),
           ev("[SUITE]", "2026-01-05T10:00:00+01:00", "2026-01-05T13:00:00+01:00")]
    dst = [nuit]
    p = r.plan(src, dst, code_apres_nuit="SUITE", duree_h=3)
    assert len(p["a_creer"]) == 1 and p["a_creer"][0]["end"].hour == 13
    assert len(p["suspects"]) == 1  # le SUITE d'1 h


def test_dn_sans_nuit_est_suspect():
    jour = ev("JOUR 7h30", "2026-01-04T07:30:00+01:00", "2026-01-04T15:00:00+01:00")
    src = [jour, ev("SUITE", "2026-01-05T10:00:00+01:00", "2026-01-05T13:00:00+01:00")]
    p = r.plan(src, [], code_apres_nuit="SUITE", duree_h=3)
    assert [e["summary"] for e in p["a_creer"]] == ["JOUR 7h30"]
    assert p["suspects"][0]["raison"] == "pas de nuit la veille"


def test_codes_exclus():
    src = [ev("ACT-A", "2026-01-15T13:30:00+01:00", "2026-01-15T17:00:00+01:00"),
           ev("CA", "2026-01-16", "2026-01-17")]
    p = r.plan(src, [], codes_exclus=["act-a"])
    assert [e["summary"] for e in p["a_creer"]] == ["CA"] and p["exclus"] == 1


def test_deplacement():
    src = [dict(ev("ACT-A", "2026-01-15T13:30:00+01:00", "2026-01-15T17:00:00+01:00"), uid="a"),
           dict(ev("[ACT-B]", "2026-01-16T17:30:00+01:00", "2026-01-16T20:00:00+01:00"), uid="b"),
           dict(ev("CA", "2026-01-17", "2026-01-18"), uid="c")]
    dst = [ev("Soir", "2026-01-16T18:00:00+01:00", "2026-01-16T20:00:00+01:00")]
    out = r.plan_deplacement(src, dst, ["act-a", "ACT-B"])
    assert [(o["uid"], o["creer"]) for o in out] == [("a", True), ("b", False)]
