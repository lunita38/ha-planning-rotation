import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "custom_components" / "rotation"))
import detail
import engine as en


import dataclasses as _dc
ST = _dc.replace(en.Settings(), rules={
    "FORF": en.Rule("forfait", 3.0, False, "autre", role="court"),
    "CONGE": en.Rule("forfait", 7.5, False, "repos", role="conge"),
    "ARRET*": en.Rule("forfait", 7.5, False, "repos", role="arret"),
    "REPOS": en.Rule("duree", 0.0, True, "repos", role="accole"),
})


def test_detail_du_mois_items_et_types():
    evs = [
        {"src": "garde", "summary": "NUIT 20H", "start": {"dateTime": "2026-12-11T20:00:00+01:00"},
         "end": {"dateTime": "2026-12-12T08:00:00+01:00"}},
        {"src": "garde", "summary": "CONGE", "start": {"date": "2026-12-21"}, "end": {"date": "2026-12-22"}},
        {"src": "garde", "summary": "FORF", "start": {"dateTime": "2026-12-01T17:00:00+01:00"},
         "end": {"dateTime": "2026-12-01T21:00:00+01:00"}},
    ]
    d = detail.month_detail(evs, "2026-12-01", "2026-12-31", ST)
    assert d["days"]["2026-12-11"]["items"][0] == {"t": "NUIT 20H", "c": "#9E9E9E", "sub": "20h–8h"}
    assert d["TY"]["garde"] == {"NUIT 20H": 1} and d["TY"]["autre"] == {"FORF": 1}
    assert d["caN"] == 1 and d["caH"] == 7.5 and d["cmeH"] == 3
    assert d["totalH"] == 12 + 3 + 7.5 + 7.5  # gardes + FORF + congé + férié du 25
    assert d["ferN"] == 1


def test_detail_regle_forfait_personnalisee():
    import engine
    st = engine.settings_from_dict({"rules": {"FORMATION": {"mode": "forfait", "heures": 6, "prime": False,
                                                              "famille": "autre"}}})
    evs = [{"src": "garde", "summary": "Formation", "start": {"date": "2026-12-08"}, "end": {"date": "2026-12-09"}}]
    d = detail.month_detail(evs, "2026-12-01", "2026-12-31", st)
    assert d["days"]["2026-12-08"]["items"][0]["sub"] == "forfait 6 h"


def test_detail_annee_mois_et_types():
    evs = [
        {"src": "garde", "summary": "NUIT 20H", "start": {"dateTime": "2026-12-11T20:00:00+01:00"},
         "end": {"dateTime": "2026-12-12T08:00:00+01:00"}},
        {"src": "garde", "summary": "CONGE", "start": {"date": "2026-12-21"}, "end": {"date": "2026-12-22"}},
    ]
    d = detail.year_detail(evs, 2026, ST)
    assert d["M"][11]["h"] == 12 and d["M"][11]["ca"] == 7.5
    assert d["TY"]["autre"]["Divers"][11] == 1
    assert d["caSet"] == {"2026-12-21": 1}


def test_grille_evenements_format_ancienne_carte():
    evs = [{"src": "ferie", "summary": "Noël", "description": "Jour férié", "location": None,
            "start": {"date": "2026-12-25"}, "end": {"date": "2026-12-26"}}]
    g = detail.grid_events(evs)
    assert g == [{"ev": {"summary": "Noël", "description": "Jour férié", "location": None,
                         "start": {"date": "2026-12-25"}, "end": {"date": "2026-12-26"}},
                  "cal": {"kind": "ferie"}}]

