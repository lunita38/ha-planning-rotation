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


def _j(s, d, h1, h2):
    return ev(s, f"2026-01-{d:02d}T{h1:02d}:00:00+01:00", f"2026-01-{d:02d}T{h2:02d}:00:00+01:00")


def test_codes_inclus_et_exclus():
    src = [_j("ACT-A", 5, 9, 12), _j("FORFAIT", 5, 13, 14), _j("REUNION", 6, 9, 10)]
    assert [e["summary"] for e in r.plan(src, [], codes_inclus=["act-a"])["a_creer"]] == ["ACT-A"]
    p = r.plan(src, [], codes_exclus=["ACT-A"])
    assert sorted(e["summary"] for e in p["a_creer"]) == ["FORFAIT", "REUNION"] and p["exclus"] == 1


def test_controle_suivre_un_code_et_un_par_jour():
    src = [_j("MATIN", 5, 8, 12), _j("SUITE", 6, 9, 10), _j("SUITE", 6, 10, 13), _j("SUITE", 9, 10, 13)]
    c = [{"codes": ["SUITE"], "un_par_jour": True, "duree_h": 3, "apres": "MATIN"}]
    p = r.plan(src, [], controles=c)
    sus = {(s["start"].day, s["raison"]) for s in p["suspects"]}
    assert (6, "durée différente de 3 h") in sus and (9, "pas de « MATIN » la veille") in sus
    assert [(e["summary"], e["start"].day) for e in p["a_creer"] if e["summary"] == "SUITE"] == [("SUITE", 6)]


def test_forcer_un_suspect():
    src = [_j("SUITE", 9, 10, 13)]
    c = [{"codes": ["SUITE"], "apres": "nuit"}]
    assert r.plan(src, [], controles=c)["a_creer"] == []
    p = r.plan(src, [], controles=c, forcer=["2026-01-09|suite"])
    assert len(p["a_creer"]) == 1 and p["suspects"] == []


def test_options_details_et_journees_entieres():
    src = [ev("ACT-A", "2026-01-05T09:00:00+01:00", "2026-01-05T10:00:00+01:00", description="d", location="l"),
           ev("Prénom", "2026-01-05", "2026-01-06")]
    p = r.plan(src, [], garder_details=False, inclure_journee=False)
    assert len(p["a_creer"]) == 1 and p["a_creer"][0]["description"] is None and p["a_creer"][0]["location"] is None


def test_traites_pour_deplacer():
    a = _j("ACT-A", 5, 9, 10); b = _j("ACT-A", 6, 9, 10)
    a["uid"] = "u1"; b["uid"] = "u2"
    p = r.plan([a, b], [a])
    assert sorted(e["uid"] for e in p["traites"]) == ["u1", "u2"] and p["deja_present"] == 1
