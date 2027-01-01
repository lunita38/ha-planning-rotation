import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "custom_components" / "rotation"))
from datetime import datetime, timezone
import engine as en


import dataclasses as _dc
ST = _dc.replace(en.Settings(), rules={
    "FORF": en.Rule("forfait", 3.0, False, "autre", role="court"),
    "CONGE": en.Rule("forfait", 7.5, False, "repos", role="conge"),
    "ARRET*": en.Rule("forfait", 7.5, False, "repos", role="arret"),
    "REPOS": en.Rule("duree", 0.0, True, "repos", role="accole"),
})


def ev(src, summary, start, end, **kw):
    return {"src": src, "summary": summary, "start": {"dateTime": start}, "end": {"dateTime": end}, **kw}


def test_garde_nuit_week_end_et_primes():
    # samedi 5 déc 2026, 20h00 -> dimanche 08h00 (Paris, UTC+1)
    r = en.compute([ev("garde", "NUIT 20H", "2026-12-05T20:00:00+01:00", "2026-12-06T08:00:00+01:00")],
                   "2026-12-01", "2026-12-31")
    d = r.days["2026-12-05"]
    assert d.h == 12 and d.g == 12
    assert d.n == 9          # 21h -> 6h
    assert d.w == 12         # samedi + dimanche


def test_evenement_trop_long_exclu():
    r = en.compute([ev("garde", "GARDE", "2026-12-02T07:00:00+01:00", "2026-12-03T07:00:00+01:00")],
                   "2026-12-01", "2026-12-31")
    assert r.days.get("2026-12-02") is None or r.days["2026-12-02"].h == 0


def test_cme_une_seule_fois_et_ca_ferie():
    evs = [ev("garde", "FORF", "2026-12-02T10:00:00+01:00", "2026-12-02T11:00:00+01:00"),
           ev("garde", "FORF", "2026-12-02T14:00:00+01:00", "2026-12-02T15:00:00+01:00"),
           {"src": "garde", "summary": "CONGE", "start": {"date": "2026-12-07"}, "end": {"date": "2026-12-08"}}]
    r = en.compute(evs, "2026-12-01", "2026-12-31", ST)
    assert r.days["2026-12-02"].total() == 3
    assert r.days["2026-12-07"].total() == 7.5
    assert r.days["2026-12-25"].f_count and r.days["2026-12-25"].total() == 7.5


def test_sept_jours_glissants():
    evs = [ev("garde", "JOUR 8H", f"2026-12-0{i}T08:00:00+01:00", f"2026-12-0{i}T18:00:00+01:00") for i in range(1, 8)]
    r = en.compute(evs, "2026-12-01", "2026-12-31")
    assert en.rolling(r, "2026-12-07") == 70 > en.Settings().roll_max_h


def test_comptes_weekend_complet_incomplet():
    evs = [ev("garde", "JOUR 8H", "2026-12-19T08:00:00+01:00", "2026-12-19T20:00:00+01:00"),
           ev("garde", "JOUR 8H", "2026-12-20T08:00:00+01:00", "2026-12-20T20:00:00+01:00"),
           ev("garde", "JOUR 7H30", "2026-12-26T07:30:00+01:00", "2026-12-26T19:30:00+01:00")]
    r = en.compute(evs, "2026-12-01", "2026-12-31")
    c = en.counts(r, "2026-12-01", "2026-12-31")
    assert c["weekends_complets"] == ["2026-12-19"] and c["weekends_incomplets"] == ["2026-12-26"]


def _jour(src, summary, d):
    nxt = en.add_days(d, 1)
    return {"src": src, "summary": summary, "start": {"date": d}, "end": {"date": nxt}}


def test_bandes_ca_week_end_et_rc_colle():
    evs = [_jour("garde", "CONGE", d) for d in ("2026-12-24", "2026-12-25", "2026-12-29")]
    evs.append(_jour("garde", "REPOS", "2026-12-28"))
    b = en.bands(evs, "2026-12-21", settings=ST)
    assert b["2026-12-26"] == "ca" and b["2026-12-27"] == "ca" and b["2026-12-28"] == "ca"
    assert "2026-12-23" not in b


def test_bandes_arret_week_end_entre_deux_at():
    evs = [_jour("garde", "ARRET 1", "2026-12-18"), _jour("garde", "ARRET 2", "2026-12-21")]
    b = en.bands(evs, "2026-12-14", settings=ST)
    assert b["2026-12-19"] == "at" and b["2026-12-20"] == "at"


def test_feries_sur_une_annee_complete():
    t = en.year_totals([], 2026)
    assert t["fer"] == 67.5 and t["ouv"] == 252  # 9 fériés en semaine en 2026


def test_regle_ajoutee_forfait_par_jour():
    st = en.settings_from_dict({"rules": {"FORMATION": {"mode": "forfait", "heures": 6, "prime": False, "famille": "autre"}}})
    evs = [{"src": "garde", "summary": "Formation", "start": {"date": "2026-12-08"}, "end": {"date": "2026-12-10"}}]
    r = en.compute(evs, "2026-12-01", "2026-12-31", st)
    assert r.days["2026-12-08"].total() == 6 and r.days["2026-12-09"].total() == 6


def test_regle_sans_prime_et_exclu():
    st = en.settings_from_dict({"rules": {"NUIT 20H": {"mode": "duree", "prime": False}, "XX": {"mode": "exclu"}}})
    evs = [ev("garde", "NUIT 20H", "2026-12-05T20:00:00+01:00", "2026-12-06T08:00:00+01:00"),
           ev("garde", "XX", "2026-12-07T08:00:00+01:00", "2026-12-07T12:00:00+01:00")]
    r = en.compute(evs, "2026-12-01", "2026-12-31", st)
    d = r.days["2026-12-05"]
    assert d.h == 12 and d.n == 0 and d.w == 0
    assert r.days.get("2026-12-07") is None


def test_reglages_chiffres():
    st = en.settings_from_dict({"max_h": 6, "ferie_h": 8, "night_from": 20, "night_to": 7})
    evs = [ev("garde", "JOUR 8H", "2026-12-02T08:00:00+01:00", "2026-12-02T18:00:00+01:00")]
    assert en.compute(evs, "2026-12-01", "2026-12-31", st).days.get("2026-12-02") is None   # > 6 h : exclu
    r = en.compute([], "2026-12-01", "2026-12-31", st)
    assert r.days["2026-12-25"].total() == 8


def test_resume_du_mois():
    evs = [ev("garde", "JOUR 8H", "2026-12-02T08:00:00+01:00", "2026-12-02T18:00:00+01:00")]
    r = en.compute(evs, "2026-12-01", "2026-12-31")
    m = en.month_report(r, "2026-12-01", "2026-12-31")
    assert m["heures"] == 10 + 7.5 and m["jours_ouvres"] == 22 and m["theorique"] == 154
    assert m["mercredis"] == ["2026-12-02"] and m["ecart"] == 17.5 - 154



def test_variantes_d_un_meme_conge_comptees_une_fois():
    st = _dc.replace(ST, rules={**ST.rules, "CA": en.Rule("forfait", 7.5, False, "repos", role="conge")})
    cong = lambda s: {"src": "garde", "summary": s, "start": {"date": "2026-12-07"}, "end": {"date": "2026-12-08"}}
    t = en.year_totals([cong("CONGE"), cong("CA")], 2026, st)
    assert t["ca"] == 7.5


def test_meme_que_forfait_compte_une_fois():
    st = en.settings_from_dict({"rules": {
        "ACT-A": {"mode": "forfait", "heures": 6, "prime": False, "famille": "autre"},
        "ACT-B": {"mode": "forfait", "heures": 6, "prime": False, "famille": "autre", "meme_que": "ACT-A"}}})
    jour = lambda s: {"src": "garde", "summary": s, "start": {"date": "2026-12-08"}, "end": {"date": "2026-12-09"}}
    assert en.compute([jour("ACT-A"), jour("ACT-B")], "2026-12-01", "2026-12-31", st).days["2026-12-08"].total() == 6
    sans = en.settings_from_dict({"rules": {k: {**v, "meme_que": ""} for k, v in {
        "ACT-A": {"mode": "forfait", "heures": 6, "prime": False, "famille": "autre"},
        "ACT-B": {"mode": "forfait", "heures": 6, "prime": False, "famille": "autre"}}.items()}})
    assert en.compute([jour("ACT-A"), jour("ACT-B")], "2026-12-01", "2026-12-31", sans).days["2026-12-08"].total() == 12


def test_meme_que_evenement_aux_memes_horaires_compte_une_fois():
    st = en.settings_from_dict({"rules": {
        "JOUR 7h30": {"mode": "duree", "prime": False, "famille": "garde"},
        "JOUR": {"mode": "duree", "prime": False, "famille": "garde", "meme_que": "JOUR 7h30"}}})
    a = lambda s: ev("garde", s, "2026-12-08T07:30:00+01:00", "2026-12-08T15:00:00+01:00")
    r = en.compute([a("JOUR 7h30"), a("JOUR")], "2026-12-01", "2026-12-31", st)
    assert r.days["2026-12-08"].total() == 7.5
