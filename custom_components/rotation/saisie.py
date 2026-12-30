"""Saisie d'une garde : horaires déduits du calendrier, un code par jour, prénom de la collègue.

Logique pure (sans Home Assistant), testée à part.
"""
from __future__ import annotations

from collections import Counter
from datetime import date, datetime, time, timedelta


def deduire_horaires(evenements: list[dict], code_canon: str, canon) -> tuple[time, timedelta] | None:
    """Heure de début et durée les plus fréquentes parmi les événements chronométrés portant ce code."""
    c: Counter = Counter()
    for e in evenements:
        if canon(e.get("summary") or "") != code_canon:
            continue
        try:
            s = datetime.fromisoformat(str(e["start"]))
            en = datetime.fromisoformat(str(e["end"]))
        except (KeyError, ValueError):
            continue
        if (s.hour, s.minute) == (0, 0) and (en.hour, en.minute) == (0, 0):
            continue  # journée entière : pas d'horaire
        c[(s.time().replace(tzinfo=None), en - s)] += 1
    if not c:
        return None
    return c.most_common(1)[0][0]


def horaires_regle(regle) -> tuple[str, time | None, time | None]:
    """Horaires réglés sur le code : (« journee », None, None), (« fixe », début, fin) ou (« deduit », None, None)."""
    if regle is None:
        return "deduit", None, None
    if getattr(regle, "journee", False):
        return "journee", None, None
    try:
        deb = time.fromisoformat(regle.debut) if getattr(regle, "debut", "") else None
        fin = time.fromisoformat(regle.fin) if getattr(regle, "fin", "") else None
    except ValueError:
        return "deduit", None, None
    if deb and fin:
        return "fixe", deb, fin
    return "deduit", None, None


def evenement(jour: date, debut: time, duree: timedelta) -> tuple[datetime, datetime]:
    d = datetime.combine(jour, debut)
    return d, d + duree


def verifier_ajout(codes_du_jour: list[str], code: str, regles: dict, canon) -> str | None:
    """Un seul code par jour, sauf codes cumulables. Retourne un message d'erreur ou None."""
    def cumulable(c: str) -> bool:
        r = regles.get(canon(c))
        return bool(r and r.cumulable)

    for autre in codes_du_jour:
        if canon(autre) == canon(code):
            return f"« {code} » est déjà saisi ce jour-là."
        if not (cumulable(autre) and cumulable(code)):
            if cumulable(code) or cumulable(autre):
                continue  # un code cumulable s'ajoute à n'importe quel autre
            return f"Ce jour a déjà « {autre} » : un seul code par jour."
    return None


def prenom_manquant(codes_du_jour: list[str], prenoms: list[str], regles: dict, canon) -> bool:
    """Vrai si un code du jour exige un prénom et qu'aucun n'est saisi."""
    exige = any((regles.get(canon(c)) and regles[canon(c)].prenom) for c in codes_du_jour)
    return exige and not prenoms


def jours_prenom_manquant(evenements: list[dict], regle_pour, canon) -> list[str]:
    """Jours (AAAA-MM-JJ) où un code exige un prénom et où aucun prénom n'est saisi.

    `regle_pour(titre)` renvoie la règle du code ou None ; un événement « journée entière »
    dont le titre n'est pas un code connu est un prénom.
    """
    try:
        from .recopie import _day, normalize
    except ImportError:  # chargé hors du paquet (tests)
        from recopie import _day, normalize

    par_jour: dict[str, dict] = {}
    for e in evenements:
        n = normalize(e)
        titre = n["summary"]
        if not titre:
            continue
        j = _day(n["start"]).isoformat()
        d = par_jour.setdefault(j, {"exige": False, "prenom": False})
        r = regle_pour(titre)
        if r is not None:
            d["exige"] = d["exige"] or bool(r.prenom)
        elif not isinstance(n["start"], datetime):
            d["prenom"] = True
    return sorted(j for j, d in par_jour.items() if d["exige"] and not d["prenom"])
