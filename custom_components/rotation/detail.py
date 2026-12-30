"""Détail du mois pour la carte « Heures du mois » (jours, types, comptes de gardes).

Reproduit exactement les structures que le JavaScript de la carte construisait lui-même
(section « Analyse des événements du mois »), pour que l'affichage reste identique.
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta

try:
    from . import engine as en
except ImportError:  # tests hors Home Assistant
    import engine as en

# Couleurs par défaut ('n' = couleur neutre du thème) : selon le rôle puis la famille de la règle.
CATC = {"garde": "#FFC107", "reunion": "#9E9E9E", "annexe": "#FF4081", "cme": "#9E9E9E",
        "ca": "#D81B60", "at": "n", "ferie": "#F2C230"}
ROLE_COL = {"court": "#9E9E9E", "conge": "#D81B60", "arret": "n", "accole": "#9C1A4B"}


def _hmc(dt: datetime) -> str:
    t = en._hm(dt)
    h, m = int(t[:2]), t[3:5]
    return f"{h}h" if m == "00" else f"{h}h{m}"


def _col(up: str, fam: str, rule=None) -> str:
    if rule is not None and rule.couleur:
        return rule.couleur
    if rule is not None and rule.role in ROLE_COL:
        return ROLE_COL[rule.role]
    if fam == "annexe":
        return "#FF4081"
    return "#FFC107" if rule is not None and fam == "garde" else "#9E9E9E"


def _lab(up: str, rule=None) -> str:
    return (rule.libelle if rule is not None and rule.libelle else up)


def _role(st, key: str) -> str:
    r = st.rules.get(key)
    return r.role if r is not None else ""


def month_detail(events: list[dict], first: str, last: str, settings: en.Settings | None = None) -> dict:
    res = en.compute(events, first, last, settings)
    st = res.settings
    lo = en.add_days(first, -6)
    hi = en.add_days(last, 6 - en.dow_of(last))
    in_month = lambda k: first <= k <= last  # noqa: E731
    in_range = lambda k: lo <= k <= hi  # noqa: E731
    days = res.days
    items: dict[str, list] = {}
    cme_done: set[str] = set()
    ca_done: set[str] = set()
    at_done: set[str] = set()
    ty: dict[str, dict] = {"garde": {}, "repos": {}, "autre": {}}
    ty_seen: set[str] = set()
    ca_set: dict[str, int] = {}
    at_set: dict[str, int] = {}
    excl_txt = f"exclu (> {st.max_h:g} h)"

    def add_item(k: str, it: dict) -> None:
        items.setdefault(k, []).append(it)

    def ty_add(grp: str, label: str, k: str, ident) -> None:
        sk = f"{grp}|{label}|{ident}"
        if sk in ty_seen:
            return
        ty_seen.add(sk)
        ty[grp][label] = ty[grp].get(label, 0) + 1

    seen: set[tuple] = set()
    for ev in events:
        sig = (ev["src"], ev.get("summary"), repr(ev.get("start")), repr(ev.get("end")))
        if sig in seen:
            continue
        seen.add(sig)
        s, e = en.parse_t(ev.get("start")), en.parse_t(ev.get("end"))
        if not s or not e:
            continue
        raw = str(ev.get("summary") or "").strip()
        up = en.canon(raw)
        k0 = en.day_key(s)
        kn = en.day_key(e - timedelta(milliseconds=1))
        src = ev["src"]
        dur = (e - s).total_seconds() / 3600
        all_day = bool((ev.get("start") or {}).get("date")) or (
            en._hm(s) == "00:00" and en._hm(e) == "00:00" and e > s and (en._ms(e) - en._ms(s)) % 86400000 == 0)
        if src == "ferie":
            continue
        if src == "garde":
            rule = st.rule_for(up, raw)
            mode = rule.mode if rule else "duree"
            fam = rule.famille if rule else "garde"
            if mode == "exclu":
                continue
            if mode == "forfait":
                key = next((k for k in st.rules if k == up), None) or next(
                    (k for k in st.rules if k.endswith("*") and (up.startswith(k[:-1]) or raw.startswith(k[:-1]))), up)
                span = []
                if all_day:
                    for i in range(61):
                        k = en.add_days(k0, i)
                        if k > kn:
                            break
                        span.append(k)
                else:
                    span = [k0]
                for k in span:
                    if not in_range(k):
                        continue
                    if _role(st, key) == "court":
                        if in_month(k):
                            ty_add("autre", _lab(key, rule), k, k)
                        if k not in cme_done:
                            cme_done.add(k)
                            add_item(k, {"t": _lab(key, rule), "c": CATC["cme"],
                                         "sub": "" if all_day else f"{_hmc(s)}–{_hmc(e)}"})
                    elif _role(st, key) == "conge":
                        if in_month(k):
                            ca_set[k] = 1
                        if k not in ca_done:
                            ca_done.add(k)
                            add_item(k, {"t": raw, "c": CATC["ca"], "sub": "congé"})
                    elif _role(st, key) == "arret":
                        if in_month(k):
                            at_set[k] = 1
                        if k not in at_done:
                            at_done.add(k)
                            add_item(k, {"t": raw, "c": CATC["at"], "sub": "arrêt"})
                    else:
                        if in_month(k):
                            ty_add("autre" if fam == "garde" else ("repos" if fam == "annexe" else fam), _lab(up, rule), k, k)
                        add_item(k, {"t": raw, "c": _col(up, fam, rule),
                                     "sub": f"forfait {rule.heures:g} h"})
                continue
            if all_day:
                for i in range(61):
                    k = en.add_days(k0, i)
                    if k > kn:
                        break
                    if not in_range(k):
                        continue
                    if in_month(k) and fam in ("repos", "autre", "annexe"):
                        ty_add("repos" if fam == "annexe" else fam, _lab(up, rule), k, k)
                    if rule is not None and (rule.role == "accole" or not (rule.famille == "repos" and rule.mode == "duree")):
                        add_item(k, {"t": raw, "c": _col(up, fam, rule), "sub": "—"})
                continue
            if not in_range(k0):
                continue
            if not re.match(r"[\[\{\(]", raw) and dur <= 1 and rule is None:
                continue
            gc = _col(up, fam, rule)
            if in_month(k0):
                ident = en._ms(s)
                if fam in ("repos", "autre", "annexe") and rule is not None:
                    ty_add("repos" if fam == "annexe" else fam, _lab(up, rule), k0, ident)
                elif dur >= 1:
                    ty_add("garde", _lab(up, rule) if rule is not None else (raw if len(raw) <= 26 else raw[:25] + "…"), k0, ident)
            if mode == "aucune":
                add_item(k0, {"t": raw, "c": gc, "sub": "repos", "excl": True})
                continue
            if dur > st.max_h:
                add_item(k0, {"t": raw, "c": gc, "sub": excl_txt, "excl": True})
                continue
            add_item(k0, {"t": raw, "c": gc, "sub": f"{_hmc(s)}–{_hmc(e)}"})
        else:
            if all_day or not in_range(k0):
                continue
            ttl = raw if len(raw) <= 22 else raw[:21] + "…"
            if dur > st.max_h:
                add_item(k0, {"t": ttl, "c": CATC[src], "sub": excl_txt, "excl": True, "info": src == "annexe"})
                continue
            if src == "annexe":
                add_item(k0, {"t": ttl, "c": CATC["annexe"], "sub": f"{_hmc(s)}–{_hmc(e)}", "info": True})
            else:
                add_item(k0, {"t": ttl, "c": CATC["reunion"], "sub": f"{_hmc(s)}–{_hmc(e)}"})

    # tranches : totaux par catégorie, primes par date civile (nuit = date du soir)
    tot = {"garde": 0.0, "reunion": 0.0}
    night_by: dict[str, float] = {}
    we_by: dict[str, float] = {}
    for q, v in res.slices.items():
        if in_month(v["day"]):
            tot[v["cat"]] += v["w"] * 0.25
        if v["g"] > 0 and in_month(v["day"]):
            pass
        if not v["g"] > 0:
            continue
        gh = v["g"] * 0.25
        mid = datetime.fromtimestamp((q * en.Q_MS + en.Q_MS / 2) / 1000, en.UTC).astimezone(en.TZ)
        dk = mid.date().isoformat()
        if mid.weekday() >= 5:
            we_by[dk] = we_by.get(dk, 0) + gh
        if mid.hour >= st.night_from or mid.hour < st.night_to:
            nk = en.add_days(dk, -1) if mid.hour < st.night_to else dk
            night_by[nk] = night_by.get(nk, 0) + gh

    out_days = {}
    for k in sorted(days):
        d = days[k]
        o = {"key": k, "h": d.h, "n": d.n, "w": d.w, "hC": d.hc, "items": items.get(k, []),
             "cme": d.cme, "ca": d.ca, "at": d.at, "ferie": d.ferie, "fCount": d.f_count}
        if d.g > 0:
            o["g"] = d.g
        out_days[k] = o
    for k, its in items.items():
        if k not in out_days:  # jour sans heures ni forfait mais avec éléments à afficher
            out_days[k] = {"key": k, "h": 0, "n": 0, "w": 0, "hC": 0, "items": its, "cme": False, "ca": False,
                           "at": False, "ferie": "", "fCount": False}
    month = [d for k, d in days.items() if in_month(k)]
    night_h = sum(d.n for d in month)
    we_h = sum(d.w for d in month)
    cme_n = sum(1 for d in month if d.cme)
    ca_n = sum(1 for d in month if d.ca)
    at_n = sum(1 for d in month if d.at)
    fer_n = sum(1 for d in month if d.f_count)
    forf_h = sum(sum(d.forfaits.values()) for d in month)
    tot_h = tot["garde"] + tot["reunion"] + forf_h + fer_n * st.ferie_h
    return {
        "days": out_days, "TY": ty, "tot": tot, "nightH": night_h, "weH": we_h, "nightBy": night_by, "weBy": we_by,
        "annexeH": sum(d.hc for d in month), "cmeN": cme_n, "caN": ca_n, "atN": at_n, "ferN": fer_n,
        "cmeH": sum(d.h_role("court") for d in month), "caH": sum(d.h_role("conge") for d in month),
        "atH": sum(d.h_role("arret") for d in month), "ferH": fer_n * st.ferie_h,
        "totalH": tot_h, "primesH": night_h + we_h,
        "gEvents": [{"s": en._ms(g.start), "e": en._ms(g.end)} for g in res.gardes],
        "caSet": ca_set, "atSet": at_set, "settings": {
            "maxH": st.max_h, "rollMaxH": st.roll_max_h, "weekMaxH": st.week_max_h, "ferieH": st.ferie_h,
            "theoH": st.theo_h, "ferieWeekend": st.ferie_weekend,
            "forfaits": {k: r.heures for k, r in st.rules.items() if r.mode == "forfait"}},
    }


def _glab(up: str, rule=None) -> str:
    """Étiquette d'une garde dans les totaux de l'année : groupe, sinon libellé ou code de la règle, sinon « Divers »."""
    if rule is None:
        return "Divers"
    return rule.groupe or rule.libelle or up


def year_detail(events: list[dict], year: int, settings: en.Settings | None = None) -> dict:
    """Détail de l'année pour la carte « année » (mêmes structures que son ancienne analyse JS)."""
    first, last = f"{year}-01-01", f"{year}-12-31"
    res = en.compute(events, first, last, settings)
    st = res.settings
    yk = lambda k: k.startswith(f"{year}-")  # noqa: E731
    mi = lambda k: int(k[5:7]) - 1  # noqa: E731
    ty: dict[str, dict] = {"garde": {}, "repos": {}, "autre": {}}
    annexe_codes = {r.libelle or k for k, r in st.rules.items() if r.famille == "annexe"}
    seen_ty: set[str] = set()
    ca_set: dict[str, int] = {}
    at_set: dict[str, int] = {}

    def ty_add(grp: str, label0: str, k: str, ident) -> None:
        sk = f"{grp}|{label0}|{ident}"
        if sk in seen_ty:
            return
        seen_ty.add(sk)
        is_c = grp == "repos" and label0 in annexe_codes
        label = "Annexe" if is_c else label0
        gg = "autre" if is_c else grp
        arr = ty[gg].setdefault(label, [0] * 12)
        arr[mi(k)] += 1

    seen: set[tuple] = set()
    for ev in events:
        sig = (ev["src"], ev.get("summary"), repr(ev.get("start")), repr(ev.get("end")))
        if sig in seen:
            continue
        seen.add(sig)
        if ev["src"] != "garde":
            continue
        s, e = en.parse_t(ev.get("start")), en.parse_t(ev.get("end"))
        if not s or not e:
            continue
        raw = str(ev.get("summary") or "").strip()
        up = en.canon(raw)
        k0 = en.day_key(s)
        kn = en.day_key(e - timedelta(milliseconds=1))
        dur = (e - s).total_seconds() / 3600
        all_day = bool((ev.get("start") or {}).get("date")) or (
            en._hm(s) == "00:00" and en._hm(e) == "00:00" and e > s and (en._ms(e) - en._ms(s)) % 86400000 == 0)
        rule = st.rule_for(up, raw)
        mode = rule.mode if rule else "duree"
        fam = rule.famille if rule else "garde"
        if mode == "exclu":
            continue
        if mode == "forfait":
            key = next((k for k in st.rules if k == up), None) or next(
                (k for k in st.rules if k.endswith("*") and (up.startswith(k[:-1]) or raw.startswith(k[:-1]))), up)
            span = []
            if all_day:
                for i in range(61):
                    k = en.add_days(k0, i)
                    if k > kn:
                        break
                    span.append(k)
            else:
                span = [k0]
            for k in span:
                if not yk(k):
                    continue
                if _role(st, key) == "court":
                    ty_add("autre", _lab(key, rule), k, k)
                elif _role(st, key) == "conge":
                    ca_set[k] = 1
                elif _role(st, key) == "arret":
                    at_set[k] = 1
                else:
                    ty_add("autre" if fam == "garde" else ("repos" if fam == "annexe" else fam), _lab(up, rule), k, k)
            continue
        if all_day:
            for i in range(61):
                k = en.add_days(k0, i)
                if k > kn:
                    break
                if yk(k) and fam in ("repos", "autre", "annexe") and rule is not None:
                    ty_add("repos" if fam == "annexe" else fam, _lab(up, rule), k, k)
            continue
        if not yk(k0):
            continue
        if not re.match(r"[\[\{\(]", raw) and dur <= 1 and rule is None:
            continue
        ident = en._ms(s)
        if fam in ("repos", "autre", "annexe") and rule is not None:
            ty_add("repos" if fam == "annexe" else fam, _lab(up, rule), k0, ident)
        elif dur >= 1:
            lab = _glab(up, rule)
            ty_add("autre" if lab == "Divers" else "garde", lab, k0, ident)

    m = [{"h": 0.0, "cme": 0.0, "ca": 0.0, "at": 0.0, "fer": 0.0, "n": 0.0, "w": 0.0, "cd": 0.0, "ouv": 0}
         for _ in range(12)]
    days_out = {}
    for k, d in res.days.items():
        if not yk(k):
            continue
        o = {"h": d.h, "n": d.n, "w": d.w, "cme": d.cme, "ca": d.ca, "at": d.at, "ferie": d.ferie}
        if d.g > 0:
            o["g"] = d.g
        days_out[k] = o
        mm = m[mi(k)]
        mm["h"] += d.h
        mm["n"] += d.n
        mm["w"] += d.w
        mm["cd"] += d.hc
        mm["cme"] += d.h_role("court")
        mm["ca"] += d.h_role("conge")
        mm["at"] += d.h_role("arret")
        mm["fer"] += d.f_h if d.f_count else 0
    k = first
    while k <= last:
        if en.dow_of(k) < 5 and not (k in res.days and res.days[k].ferie):
            m[mi(k)]["ouv"] += 1
        k = en.add_days(k, 1)
    night_by: dict[str, float] = {}
    for q, v in res.slices.items():
        if not v["g"] > 0 or not yk(v["day"]):
            continue
        mid = datetime.fromtimestamp((q * en.Q_MS + en.Q_MS / 2) / 1000, en.UTC).astimezone(en.TZ)
        if mid.hour >= st.night_from or mid.hour < st.night_to:
            dk = mid.date().isoformat()
            nk = en.add_days(dk, -1) if mid.hour < st.night_to else dk
            night_by[nk] = night_by.get(nk, 0) + v["g"] * 0.25
    return {
        "days": days_out, "M": m, "TY": ty, "caSet": ca_set, "atSet": at_set, "nightBy": night_by,
        "gEvents": [{"s": en._ms(g.start), "e": en._ms(g.end)} for g in res.gardes if yk(en.day_key(g.start))],
        "settings": {
            "maxH": st.max_h, "ferieH": st.ferie_h, "theoH": st.theo_h, "ferieWeekend": st.ferie_weekend,
            "nightFrom": st.night_from, "nightTo": st.night_to,
            "forfaits": {k: r.heures for k, r in st.rules.items() if r.mode == "forfait"}},
    }


def grid_events(events: list[dict]) -> list[dict]:
    """Événements bruts pour la grille 4×7, au format que lisait l'ancienne carte."""
    return [{"ev": {"summary": e.get("summary"), "description": e.get("description"),
                    "location": e.get("location"), "start": e.get("start"), "end": e.get("end")},
             "cal": {"kind": e["src"]}} for e in events]
