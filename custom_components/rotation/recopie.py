"""Recopie d'un calendrier vers un autre (ex. import local -> calendrier Google).

Logique pure (sans Home Assistant) : comparer deux listes d'événements et dire
ce qui manque dans la cible. Rejouable : un événement déjà présent n'est jamais recréé.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

_BRACKETS = re.compile(r"[\[\](){}]")


def _parse(v: str) -> datetime | date:
    v = str(v)
    if "T" in v:
        return datetime.fromisoformat(v)
    return date.fromisoformat(v)


def normalize(e: dict) -> dict:
    """Une journée entière stockée minuit-minuit (par pas de 24 h) devient une vraie journée entière."""
    s, en = _parse(e["start"]), _parse(e["end"])
    if isinstance(s, datetime) and isinstance(en, datetime):
        if (s.hour, s.minute, s.second) == (0, 0, 0) and (en.hour, en.minute, en.second) == (0, 0, 0) and en > s:
            s, en = s.date(), en.date()
    return {"summary": (e.get("summary") or "").strip(), "description": e.get("description"),
            "location": e.get("location"), "start": s, "end": en,
            "uid": e.get("uid"), "recurrence_id": e.get("recurrence_id")}


def _day(v) -> date:
    return v.date() if isinstance(v, datetime) else v


def code_of(summary: str) -> str:
    return _BRACKETS.sub("", summary or "").strip().casefold()


def _key(e: dict, uniques: set[str]) -> tuple:
    c = code_of(e["summary"])
    if c in uniques:
        return ("unique", _day(e["start"]), c)
    return (e["summary"], e["start"].isoformat(), e["end"].isoformat())


def _is_night_ending(e: dict, day: date) -> bool:
    """Événement chronométré qui commence la veille ou avant et finit ce jour-là avant midi."""
    s, en = e["start"], e["end"]
    return (isinstance(s, datetime) and isinstance(en, datetime)
            and en.date() == day and en.hour < 12 and s.date() < day)


def _follows(events: list[dict], day: date, apres: str) -> bool:
    """« nuit » : un événement de nuit finit ce jour-là ; sinon un événement portant ce code
    la veille ou finissant ce jour-là."""
    if apres == "nuit":
        return any(_is_night_ending(n, day) for n in events)
    c = code_of(apres)
    return any(code_of(n["summary"]) == c and (_day(n["start"]) == day - timedelta(days=1) or _day(n["end"]) == day)
               for n in events)


def controles_depuis(code_apres_nuit: str | None, duree_h: float | None, controles: list[dict] | None) -> list[dict]:
    """Contrôles normalisés : {codes, un_par_jour, duree_h, apres}. L'ancien couple
    code_apres_nuit/duree_h devient un contrôle (un par jour, après une nuit)."""
    out = []
    if code_apres_nuit:
        out.append({"codes": [code_apres_nuit], "un_par_jour": True, "duree_h": duree_h, "apres": "nuit"})
    for c in controles or []:
        codes = [x for x in (c.get("codes") or []) if str(x).strip()]
        if codes:
            out.append({"codes": codes, "un_par_jour": bool(c.get("un_par_jour")),
                        "duree_h": c.get("duree_h") or None, "apres": (c.get("apres") or "").strip() or None})
    return out


def cle_forcee(e: dict) -> str:
    return f"{_day(e['start']).isoformat()}|{code_of(e['summary'])}"


def plan(source: list[dict], cible: list[dict], *, code_apres_nuit: str | None = None,
         duree_h: float | None = None, codes_exclus: list[str] | None = None,
         codes_inclus: list[str] | None = None, controles: list[dict] | None = None,
         forcer: list[str] | None = None, garder_details: bool = True,
         inclure_journee: bool = True) -> dict:
    """Retourne {"a_creer": [...], "deja_present": n, "suspects": [...], "traites": [...]}.

    controles : règles par code. Un événement qui ne passe pas son contrôle (un seul par jour,
    durée attendue, doit suivre une nuit ou un autre code) est « suspect » et n'est pas recopié,
    sauf s'il est dans `forcer` (« AAAA-MM-JJ|code »).
    traites : événements de la source recopiés ou déjà présents (ceux qu'un « déplacer » retire).
    """
    ctrl = controles_depuis(code_apres_nuit, duree_h, controles)
    par_code: dict[str, list[dict]] = {}
    for c in ctrl:
        for code in c["codes"]:
            par_code.setdefault(code_of(code), []).append(c)
    uniques = {k for k, cs in par_code.items() if any(c["un_par_jour"] for c in cs)}
    exclus = {code_of(c) for c in (codes_exclus or [])}
    inclus = {code_of(c) for c in (codes_inclus or [])}
    forces = {str(f).strip().casefold() for f in (forcer or [])}
    src = [normalize(e) for e in source]
    if not inclure_journee:
        src = [e for e in src if isinstance(e["start"], datetime)]
    ignores = sum(1 for e in src if code_of(e["summary"]) in exclus or (inclus and code_of(e["summary"]) not in inclus))
    src = [e for e in src if code_of(e["summary"]) not in exclus and (not inclus or code_of(e["summary"]) in inclus)]
    dst = [normalize(e) for e in cible]
    contexte = src + dst
    present = {_key(e, uniques) for e in dst}
    a_creer, suspects, traites, deja = [], [], [], 0
    for e in sorted(src, key=lambda x: (_day(x["start"]), x["summary"])):
        k = _key(e, uniques)
        d = _day(e["start"])
        raison = None
        for c in par_code.get(code_of(e["summary"]), []):
            if c["apres"] and not _follows(contexte, d, c["apres"]):
                raison = "pas de nuit la veille" if c["apres"] == "nuit" else f"pas de « {c['apres']} » la veille"
            elif (c["duree_h"] and isinstance(e["start"], datetime) and isinstance(e["end"], datetime)
                  and abs((e["end"] - e["start"]) - timedelta(hours=c["duree_h"])) > timedelta(minutes=1)):
                raison = f"durée différente de {c['duree_h']:g} h"
            if raison:
                break
        if raison and cle_forcee(e) not in forces:
            suspects.append({**e, "raison": raison})
            continue
        if not garder_details:
            e = {**e, "description": None, "location": None}
        if k in present:
            deja += 1
            traites.append(e)
            continue
        present.add(k)
        a_creer.append(e)
        traites.append(e)
    return {"a_creer": a_creer, "deja_present": deja, "suspects": suspects, "exclus": ignores, "traites": traites}


def service_fields(e: dict) -> dict:
    """Champs du service calendar.create_event pour un événement normalisé."""
    out = {"summary": e["summary"]}
    if e.get("description"):
        out["description"] = e["description"]
    if e.get("location"):
        out["location"] = e["location"]
    if isinstance(e["start"], datetime):
        out["start_date_time"], out["end_date_time"] = e["start"], e["end"]
    else:
        out["start_date"], out["end_date"] = e["start"].isoformat(), e["end"].isoformat()
    return out


def plan_deplacement(source: list[dict], cible: list[dict], codes: list[str]) -> list[dict]:
    """Événements de la source portant l'un des codes : à supprimer de la source ;
    à recréer dans la cible seulement si la cible n'a aucun événement ce jour-là."""
    wanted = {code_of(c) for c in codes}
    jours_cible = {_day(normalize(e)["start"]) for e in cible}
    out, vus = [], set()
    for raw in source:
        e = normalize(raw)
        if code_of(e["summary"]) not in wanted:
            continue
        d = _day(e["start"])
        creer = d not in jours_cible and d not in vus
        if creer:
            vus.add(d)
        out.append({"event": e, "uid": raw.get("uid"), "recurrence_id": raw.get("recurrence_id"), "creer": creer})
    return out
