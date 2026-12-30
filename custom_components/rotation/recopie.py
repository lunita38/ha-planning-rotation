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
            "location": e.get("location"), "start": s, "end": en}


def _day(v) -> date:
    return v.date() if isinstance(v, datetime) else v


def code_of(summary: str) -> str:
    return _BRACKETS.sub("", summary or "").strip().casefold()


def _key(e: dict, code_unique: str | None) -> tuple:
    if code_unique and code_of(e["summary"]) == code_unique:
        return ("unique", _day(e["start"]))
    return (e["summary"], e["start"].isoformat(), e["end"].isoformat())


def _is_night_ending(e: dict, day: date) -> bool:
    """Événement chronométré qui commence la veille ou avant et finit ce jour-là avant midi."""
    s, en = e["start"], e["end"]
    return (isinstance(s, datetime) and isinstance(en, datetime)
            and en.date() == day and en.hour < 12 and s.date() < day)


def plan(source: list[dict], cible: list[dict], *, code_apres_nuit: str | None = None,
         duree_h: float | None = None, codes_exclus: list[str] | None = None) -> dict:
    """Retourne {"a_creer": [...], "deja_present": n, "suspects": [...]}.

    code_apres_nuit : un code (ex. « SUITE ») qui n'est valable que le lendemain d'une nuit,
    une seule fois par jour, et (si duree_h) avec cette durée. Les autres sont « suspects »
    et ne sont pas recopiés.
    """
    cu = code_of(code_apres_nuit) if code_apres_nuit else None
    exclus = {code_of(c) for c in (codes_exclus or [])}
    src = [normalize(e) for e in source]
    ignores = sum(1 for e in src if code_of(e["summary"]) in exclus)
    src = [e for e in src if code_of(e["summary"]) not in exclus]
    dst = [normalize(e) for e in cible]
    nuits = src + dst
    present = {_key(e, cu) for e in dst}
    a_creer, suspects, deja = [], [], 0
    for e in sorted(src, key=lambda x: (_day(x["start"]), x["summary"])):
        k = _key(e, cu)
        if cu and k[0] == "unique":
            d = _day(e["start"])
            if not any(_is_night_ending(n, d) for n in nuits):
                suspects.append({**e, "raison": "pas de nuit la veille"})
                continue
            if duree_h is not None and isinstance(e["start"], datetime) and isinstance(e["end"], datetime):
                if abs((e["end"] - e["start"]) - timedelta(hours=duree_h)) > timedelta(minutes=1):
                    suspects.append({**e, "raison": f"durée différente de {duree_h} h"})
                    continue
        if k in present:
            deja += 1
            continue
        present.add(k)
        a_creer.append(e)
    return {"a_creer": a_creer, "deja_present": deja, "suspects": suspects, "exclus": ignores}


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
