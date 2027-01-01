"""Calcul des heures du planning (port du JavaScript de la vue « gardes »).

Module pur (aucune dépendance à Home Assistant) pour pouvoir le tester seul.
Les règles de comptage sont des données : des réglages chiffrés (`Settings`) et une
table de règles par code (`Rule`). Les valeurs par défaut reproduisent l'ancien JavaScript.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Paris")
UTC = timezone.utc

KNOWN_CODES: set[str] = set()   # aucun code n'est connu d'avance : tout se déclare dans les règles
ALIAS: dict[str, str] = {}
Q_MS = 15 * 60 * 1000
PRI = {"reunion": 1, "garde": 3}
_FERIE_RE = re.compile(r"f[ée]ri[ée]", re.I)

MODES = ("duree", "forfait", "aucune", "exclu")
FAMILLES = ("garde", "repos", "autre", "annexe")
ROLES = ("", "court", "conge", "arret", "accole")


@dataclass(frozen=True)
class Rule:
    """Comportement d'un code d'événement (calendrier de gardes).

    duree   : heures = durée de l'événement (tranches de 15 min)
    forfait : `heures` par jour (une fois par jour et par code)
    aucune  : l'événement n'apporte aucune heure
    exclu   : ignoré
    prime   : les heures de nuit et de week-end comptent pour les primes (mode duree)
    famille : garde, repos, autre ou annexe (affichage des types ; annexe = heures informatives)
    """
    mode: str = "duree"
    heures: float = 0.0
    prime: bool = True
    famille: str = "garde"
    couleur: str = ""   # couleur des cartes (#RRGGBB), vide = couleur de la famille
    role: str = ""      # court = forfait compté à part ; conge / arret = bande de la grille ; accole = repos collé aux congés
    groupe: str = ""    # regroupement dans les totaux de l'année (ex. « Nuits »)
    libelle: str = ""   # nom affiché dans les types (sinon le code)
    prenom: bool = False     # saisie : le prénom de la collègue est obligatoire pour ce code
    cumulable: bool = False  # saisie : peut s'ajouter à un autre code le même jour
    calendrier: str = ""     # saisie : calendrier où écrire ce code (vide = calendrier de saisie des gardes)
    journee: bool = False    # saisie : événement sur toute la journée
    debut: str = ""          # saisie : heure de début HH:MM (vide = déduite du calendrier)
    fin: str = ""            # saisie : heure de fin HH:MM (si elle précède le début, le lendemain)
    masque: bool = False     # saisie : code masqué de la barre de saisie rapide (reste dans la fenêtre du jour)
    meme_que: str = ""       # code d'une autre règle désignant la même chose : jamais compté deux fois le même jour


# Une clé qui finit par « * » est un préfixe (« ARRET* » vaut pour « ARRET 1 », « ARRET 2 »…).
DEFAULT_RULES: dict[str, Rule] = {}


@dataclass(frozen=True)
class Settings:
    ferie_h: float = 7.5        # heures par jour férié non travaillé
    ferie_weekend: bool = False
    theo_h: float = 7.0         # heures théoriques par jour ouvré
    roll_max_h: float = 60.0    # alerte au-delà de ce nombre d'heures sur 7 jours glissants
    week_max_h: float = 37.5    # semaine mise en valeur au-delà
    max_h: float = 13.0         # un événement de plus de 13 h est exclu
    night_from: int = 21
    night_to: int = 6
    rules: dict = field(default_factory=lambda: dict(DEFAULT_RULES))

    def equiv(self, raw: str) -> str:
        """Code « de référence » : celui de la règle dont ce code est une variante (`meme_que`), sinon lui-même."""
        up = canon(raw)
        r = self.rule_for(up, str(raw))
        return canon(r.meme_que) if r is not None and r.meme_que else up

    def rule_for(self, up: str, raw: str) -> Rule | None:
        r = self.rules.get(up)
        if r is not None:
            return r
        for k, v in self.rules.items():
            if k.endswith("*") and (up.startswith(k[:-1]) or raw.startswith(k[:-1])):
                return v
        return None


def settings_from_dict(d: dict | None) -> Settings:
    """Construit les réglages depuis les options HA (clés absentes = valeurs par défaut)."""
    d = d or {}
    base = Settings()
    kw = {k: d[k] for k in ("ferie_h", "ferie_weekend", "theo_h", "roll_max_h", "week_max_h", "max_h",
                            "night_from", "night_to") if k in d}
    if "night_from" in kw:
        kw["night_from"] = int(kw["night_from"])
    if "night_to" in kw:
        kw["night_to"] = int(kw["night_to"])
    rules = d.get("rules")
    if rules is not None:
        kw["rules"] = {canon(k) if not k.endswith("*") else k: Rule(
            v.get("mode", "duree") if v.get("mode") in MODES else "duree",
            float(v.get("heures", 0) or 0), bool(v.get("prime", True)),
            v.get("famille", "garde") if v.get("famille") in FAMILLES else "garde",
            str(v.get("couleur", "") or ""),
            v.get("role", "") if v.get("role", "") in ROLES else "",
            str(v.get("groupe", "") or ""), str(v.get("libelle", "") or ""),
            bool(v.get("prenom", False)), bool(v.get("cumulable", False)),
            str(v.get("calendrier", "") or ""), bool(v.get("journee", False)),
            _hhmm(v.get("debut")), _hhmm(v.get("fin")), bool(v.get("masque", False)), str(v.get("meme_que", "") or "").strip()) for k, v in rules.items()}
    return replace(base, **kw)


def _hhmm(v) -> str:
    """Heure « HH:MM » valide, sinon chaîne vide."""
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})(?::\d{2})?\s*", str(v or ""))
    if not m or int(m[1]) > 23 or int(m[2]) > 59:
        return ""
    return f"{int(m[1]):02d}:{m[2]}"


def canon(s: str) -> str:
    u = str(s).upper()
    return ALIAS.get(re.sub(r"[\s\-_.]", "", u), u)


def fr_holidays(y: int) -> dict[str, str]:
    """Jours fériés légaux (même algorithme que le JS)."""
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mo = (h + l - 7 * m + 114) // 31
    dy = ((h + l - 7 * m + 114) % 31) + 1
    easter = date(y, mo, dy)

    def plus(n: int) -> str:
        return (easter + timedelta(days=n)).isoformat()

    return {
        f"{y}-01-01": "Jour de l'An", plus(1): "Lundi de Pâques", f"{y}-05-01": "Fête du Travail",
        f"{y}-05-08": "Victoire 1945", plus(39): "Ascension", plus(50): "Lundi de Pentecôte",
        f"{y}-07-14": "Fête nationale", f"{y}-08-15": "Assomption", f"{y}-11-01": "Toussaint",
        f"{y}-11-11": "Armistice", f"{y}-12-25": "Noël",
    }


def day_key(dt: datetime) -> str:
    return dt.astimezone(TZ).date().isoformat()


def add_days(key: str, n: int) -> str:
    return (date.fromisoformat(key) + timedelta(days=n)).isoformat()


def dow_of(key: str) -> int:
    return date.fromisoformat(key).weekday()  # lundi = 0


def _ms(dt: datetime) -> int:
    return int(round(dt.timestamp() * 1000))


def parse_t(o: dict | None) -> datetime | None:
    if not o:
        return None
    if o.get("dateTime"):
        return datetime.fromisoformat(str(o["dateTime"]).replace("Z", "+00:00")).astimezone(UTC)
    if o.get("date"):
        return datetime.fromisoformat(o["date"] + "T00:00:00").replace(tzinfo=TZ).astimezone(UTC)
    return None


def _hm(dt: datetime) -> str:
    return dt.astimezone(TZ).strftime("%H:%M")




@dataclass
class Day:
    key: str
    h: float = 0.0       # heures de gardes + réunions (tranches de 15 min)
    g: float = 0.0       # dont gardes
    n: float = 0.0       # heures de nuit (gardes ouvrant droit aux primes)
    w: float = 0.0       # heures de week-end (idem)
    hc: float = 0.0      # heures annexes (informatif)
    forfaits: dict = field(default_factory=dict)   # code -> heures forfaitaires du jour
    roles: dict = field(default_factory=dict)   # code de forfait -> rôle (court, conge, arret)
    ferie: str = ""
    f_count: bool = False
    f_h: float = 0.0

    @property
    def cme(self) -> bool:
        return self.has_role("court")

    @property
    def ca(self) -> bool:
        return self.has_role("conge")

    @property
    def at(self) -> bool:
        return self.has_role("arret")

    def has_role(self, role: str) -> bool:
        return any(self.roles.get(k) == role for k in self.forfaits)

    def h_role(self, role: str) -> float:
        return sum(h for k, h in self.forfaits.items() if self.roles.get(k) == role)

    def total(self) -> float:
        return self.h + sum(self.forfaits.values()) + (self.f_h if self.f_count else 0)


@dataclass
class Garde:
    start: datetime
    end: datetime
    summary: str


@dataclass
class Result:
    days: dict[str, Day] = field(default_factory=dict)
    gardes: list[Garde] = field(default_factory=list)
    settings: Settings = field(default_factory=Settings)
    slices: dict = field(default_factory=dict)   # tranches de 15 min (pour le détail)


def compute(events: list[dict], first: str, last: str, settings: Settings | None = None) -> Result:
    """events : [{src: garde|reunion|annexe|ferie, summary, start, end, description}].

    Équivalent du JS pour une plage `first`..`last` : seuls les jours de la plage
    (élargie de 6 jours avant, comme `inRange`) sont retenus.
    """
    st = settings or Settings()
    lo, hi = add_days(first, -6), add_days(last, 6 - dow_of(last))
    res = Result(settings=st)
    days = res.days

    def get(k: str) -> Day:
        d = days.get(k)
        if d is None:
            d = days[k] = Day(k, roles={c: r.role for c, r in st.rules.items() if r.role})
        return d

    sl: dict[int, dict] = res.slices
    slc: dict[int, dict] = {}

    def mark(s: datetime, e: datetime, key: str, cat: str, is_g: bool) -> None:
        s_ms, e_ms = _ms(s), _ms(e)
        for q in range(s_ms // Q_MS, (e_ms - 1) // Q_MS + 1):
            w = (min(e_ms, (q + 1) * Q_MS) - max(s_ms, q * Q_MS)) / Q_MS
            if w <= 0:
                continue
            cur = sl.get(q)
            if cur is None:
                sl[q] = {"w": w, "cat": cat, "g": w if is_g else 0.0, "day": key}
            else:
                cur["w"] = max(cur["w"], w)
                if PRI[cat] > PRI[cur["cat"]]:
                    cur["cat"] = cat
                if is_g:
                    cur["g"] = max(cur["g"], w)

    def mark_c(s: datetime, e: datetime, key: str) -> None:
        s_ms, e_ms = _ms(s), _ms(e)
        for q in range(s_ms // Q_MS, (e_ms - 1) // Q_MS + 1):
            w = (min(e_ms, (q + 1) * Q_MS) - max(s_ms, q * Q_MS)) / Q_MS
            if w <= 0:
                continue
            cur = slc.get(q)
            if cur is None:
                slc[q] = {"w": w, "day": key}
            else:
                cur["w"] = max(cur["w"], w)

    def rule_key(up: str, raw: str) -> str:
        if up in st.rules:
            return up
        for k in st.rules:
            if k.endswith("*") and (up.startswith(k[:-1]) or raw.startswith(k[:-1])):
                return k
        return up

    seen: set[tuple] = set()
    for ev in events:
        sig = (ev["src"], st.equiv(str(ev.get("summary") or "").strip()), repr(ev.get("start")), repr(ev.get("end")))
        if sig in seen:
            continue
        seen.add(sig)
        s, e = parse_t(ev.get("start")), parse_t(ev.get("end"))
        if not s or not e:
            continue
        raw = str(ev.get("summary") or "").strip()
        up = canon(raw)
        k0 = day_key(s)
        kn = day_key(e - timedelta(milliseconds=1))
        src = ev["src"]
        dur = (e - s).total_seconds() / 3600
        all_day = bool((ev.get("start") or {}).get("date")) or (
            _hm(s) == "00:00" and _hm(e) == "00:00" and e > s
            and (_ms(e) - _ms(s)) % 86400000 == 0)
        if src == "ferie":
            if _FERIE_RE.search(str(ev.get("description") or "")):
                for i in range(61):
                    k = add_days(k0, i)
                    if k > kn:
                        break
                    if lo <= k <= hi:
                        get(k).ferie = raw
            continue
        if src == "garde":
            rule = st.rule_for(up, raw)
            if rule is not None and rule.mode == "exclu":
                continue
            if rule is not None and rule.mode == "forfait":
                key = rule_key(up, raw)
                if rule.meme_que:
                    key = canon(rule.meme_que)  # deux codes pour la même chose : une seule ligne par jour
                span = []
                if all_day:
                    for i in range(61):
                        k = add_days(k0, i)
                        if k > kn:
                            break
                        span.append(k)
                else:
                    span = [k0]
                for k in span:
                    if lo <= k <= hi:
                        day = get(k)
                        if rule.role in ("court", "conge", "arret"):
                            # variantes d'écriture d'un même rôle (« CA » et « [CA] ») : un seul forfait par jour
                            for other in [c for c in day.forfaits if c != key and day.roles.get(c) == rule.role]:
                                del day.forfaits[other]
                        day.forfaits[key] = rule.heures
                continue
            if all_day:
                continue
            if not (lo <= k0 <= hi):
                continue
            if up not in KNOWN_CODES and rule is None and not re.match(r"[\[\{\(]", raw) and dur <= 1:
                continue  # note courte (prénom saisi sur 30 minutes)
            if rule is not None and rule.mode == "aucune":
                continue
            if dur > st.max_h:
                continue
            mark(s, e, k0, "garde", rule.prime if rule is not None else True)
            if dur >= 1 and not any(g.start == s and g.end == e for g in res.gardes):
                res.gardes.append(Garde(s, e, raw))
        else:
            if all_day or not (lo <= k0 <= hi):
                continue
            if dur > st.max_h:
                continue
            if src == "annexe":
                mark_c(s, e, k0)
            else:
                mark(s, e, k0, "reunion", False)

    for y in range(int(lo[:4]), int(hi[:4]) + 1):
        for k, name in fr_holidays(y).items():
            if lo <= k <= hi and not get(k).ferie:
                get(k).ferie = name

    for q, v in sl.items():
        d = get(v["day"])
        d.h += v["w"] * 0.25
        if v["g"] > 0:
            gh = v["g"] * 0.25
            d.g += gh
            if not (first <= v["day"] <= last):
                continue  # comme le JS : primes seulement dans le mois
            mid = datetime.fromtimestamp((q * Q_MS + Q_MS / 2) / 1000, UTC).astimezone(TZ)
            if mid.weekday() >= 5:
                d.w += gh
            if mid.hour >= st.night_from or mid.hour < st.night_to:
                d.n += gh
    for v in slc.values():
        if first <= v["day"] <= last:  # informatif, comme le JS : mois seulement
            get(v["day"]).hc += v["w"] * 0.25
    for k, d in days.items():
        if d.ferie and (st.ferie_weekend or dow_of(k) < 5) and not d.h > 0 and not d.forfaits:
            d.f_count = True
            d.f_h = st.ferie_h
    return res


def rolling(res: Result, end_key: str, n: int = 7) -> float:
    """Total des n jours se terminant à end_key (heures classiques)."""
    return sum(res.days[k].total() for i in range(n)
               if (k := add_days(end_key, -i)) in res.days)


def month_totals(res: Result, first: str, last: str) -> dict[str, float]:
    month = [d for k, d in res.days.items() if first <= k <= last]
    return {
        "heures": sum(d.total() for d in month),
        "nuit": sum(d.n for d in month),
        "weekend": sum(d.w for d in month),
        "annexe": sum(d.hc for d in month),
    }


def month_report(res: Result, first: str, last: str) -> dict:
    """Résumé du mois : heures, primes, annexes, théorique et écart, comptes."""
    t = month_totals(res, first, last)
    st = res.settings
    ouv = 0
    k = first
    while k <= last:
        if dow_of(k) < 5 and not (k in res.days and res.days[k].ferie):
            ouv += 1
        k = add_days(k, 1)
    theo = ouv * st.theo_h
    c = counts(res, first, last)
    return {
        "heures": t["heures"], "nuit": t["nuit"], "weekend": t["weekend"], "primes": t["nuit"] + t["weekend"],
        "annexe": t["annexe"], "jours_ouvres": ouv, "theorique": theo, "ecart": t["heures"] - theo,
        "mercredis": c["mercredis"], "vendredis_nuit": c["vendredis_nuit"],
        "weekends_complets": c["weekends_complets"], "weekends_incomplets": c["weekends_incomplets"],
        "weekend_gardes": c["weekend_gardes"],
    }


def next_garde(res: Result, now: datetime) -> Garde | None:
    fut = [g for g in res.gardes if g.end > now]
    return min(fut, key=lambda g: g.start) if fut else None


def _paris_ms(key: str, hour: int) -> int:
    y, m, d = (int(x) for x in key.split("-"))
    return _ms(datetime(y, m, d, hour, 0, tzinfo=TZ))


def counts(res: Result, first: str, last: str) -> dict:
    """Mercredis travaillés, vendredis de nuit, week-ends complets/incomplets (gardes seulement)."""
    mer: dict[str, int] = {}
    ven: dict[str, int] = {}
    for g in res.gardes:
        loc = g.start.astimezone(TZ)
        k = loc.date().isoformat()
        mins = loc.hour * 60 + loc.minute
        dw = dow_of(k)
        if dw == 2 and 420 <= mins <= 1410:
            mer[k] = mer.get(k, 0) + 1
        if dw == 4 and mins >= 1170:
            ven[k] = ven.get(k, 0) + 1
    out = {"mercredis": [], "vendredis_nuit": [], "weekends_complets": [], "weekends_incomplets": [], "weekend_gardes": 0}
    k = first
    while k <= last:
        if k in mer:
            out["mercredis"].append(k)
        if k in ven:
            out["vendredis_nuit"].append(k)
        if dow_of(k) == 5:
            ws, we = _paris_ms(k, 8), _paris_ms(add_days(k, 2), 0)
            ng = sum(1 for g in res.gardes if _ms(g.start) < we and _ms(g.end) > ws)
            out["weekend_gardes"] += ng
            if ng >= 2:
                out["weekends_complets"].append(k)
            elif ng == 1:
                out["weekends_incomplets"].append(k)
        k = add_days(k, 1)
    return out


def bands(events: list[dict], monday: str, weeks: int = 4, settings: Settings | None = None) -> dict[str, str]:
    """Bandes de la grille : 'at' (règle de rôle arrêt) ou 'ca' (rôle congé + repos collés + week-ends vides entre)

    Port de la grille : renvoie {jour: 'at'|'ca'} pour les jours de la plage affichée.
    """
    st = settings or Settings()
    garde: dict[str, list[dict]] = {}
    fer: dict[str, str] = {}
    seen: set[tuple] = set()
    for ev in events:
        sig = (ev["src"], st.equiv(str(ev.get("summary") or "").strip()), repr(ev.get("start")), repr(ev.get("end")))
        if sig in seen:
            continue
        seen.add(sig)
        s, e = parse_t(ev.get("start")), parse_t(ev.get("end"))
        if not s or not e:
            continue
        all_day = bool((ev.get("start") or {}).get("date")) or (
            _hm(s) == "00:00" and _hm(e) == "00:00" and e > s and (_ms(e) - _ms(s)) % 86400000 == 0)
        raw = str(ev.get("summary") or "").strip()
        first_key, last_key = day_key(s), day_key(e - timedelta(milliseconds=1))
        keys = []
        if ev["src"] == "garde" and not all_day:
            keys.append(first_key)
        else:
            for i in range(61):
                k = add_days(first_key, i)
                if k > last_key:
                    break
                keys.append(k)
        if not keys:
            keys.append(first_key)
        if ev["src"] == "ferie":
            if _FERIE_RE.search(str(ev.get("description") or "").strip()):
                for k in keys:
                    fer[k] = raw
            continue
        if ev["src"] != "garde":
            continue
        rec = {"raw": raw, "up": canon(raw), "all_day": all_day, "dur": (e - s).total_seconds()}
        for k in keys:
            garde.setdefault(k, []).append(rec)

    st_b = settings or Settings()

    def is_code(g: dict) -> bool:
        return g["up"] in KNOWN_CODES or st_b.rule_for(g["up"], g["raw"]) is not None or bool(re.match(r"[\[\{\(]", g["raw"])) or (not g["all_day"] and g["dur"] > 3600)

    keys_all = [add_days(monday, i) for i in range(-8, weeks * 7 + 8)]
    has_code = lambda k: any(is_code(g) for g in garde.get(k, []))  # noqa: E731
    wk_end = lambda k: dow_of(k) >= 5  # noqa: E731
    def role_is(g: dict, role: str) -> bool:
        r = st_b.rule_for(g["up"], g["raw"])
        return r is not None and r.role == role

    is_rc = lambda k: any(role_is(g, "accole") for g in garde.get(k, []))  # noqa: E731
    at_raw = {k: any(role_is(g, "arret") for g in garde.get(k, [])) for k in keys_all}
    ca_raw = {k: any(role_is(g, "conge") for g in garde.get(k, [])) for k in keys_all}
    at: dict[str, bool] = {}
    n = len(keys_all)
    for i, k in enumerate(keys_all):
        at[k] = at_raw[k]
        if not at[k] and wk_end(k) and not has_code(k):
            j = i - 1
            while j >= 0 and wk_end(keys_all[j]) and not has_code(keys_all[j]):
                j -= 1
            j2 = i + 1
            while j2 < n and wk_end(keys_all[j2]) and not has_code(keys_all[j2]):
                j2 += 1
            if j >= 0 and j2 < n and at_raw[keys_all[j]] and at_raw[keys_all[j2]]:
                at[k] = True
    band = {k: bool(ca_raw[k]) and k not in fer and not at[k] for k in keys_all}
    empty_wk = lambda k: wk_end(k) and not has_code(k) and k not in fer  # noqa: E731

    def nb(i: int, d: int) -> bool:
        j = i + d
        while 0 <= j < n and empty_wk(keys_all[j]) and not band[keys_all[j]]:
            j += d
        return 0 <= j < n and band[keys_all[j]]

    for _ in range(14):
        changed = False
        for i, k in enumerate(keys_all):
            if band[k] or k in fer or at[k]:
                continue
            if (is_rc(k) and (nb(i, -1) or nb(i, 1))) or (empty_wk(k) and nb(i, -1) and nb(i, 1)):
                band[k] = True
                changed = True
        if not changed:
            break
    return {k: ("at" if at[k] else "ca") for k in keys_all if at[k] or band[k]}




def year_totals(events: list[dict], year: int, settings: Settings | None = None) -> dict[str, float]:
    """Totaux de l'année (carte « année ») : mêmes règles que le mois, sommées sur l'année civile."""
    first, last = f"{year}-01-01", f"{year}-12-31"
    res = compute(events, first, last, settings)
    st = res.settings
    t = {"h": 0.0, "cme": 0.0, "ca": 0.0, "at": 0.0, "fer": 0.0, "n": 0.0, "w": 0.0, "cd": 0.0,
         "ouv": 0, "autres_forfaits": 0.0}
    for k, d in res.days.items():
        if not (first <= k <= last):
            continue
        t["h"] += d.h
        t["n"] += d.n
        t["w"] += d.w
        t["cd"] += d.hc
        for code, h in d.forfaits.items():
            role = d.roles.get(code, "")
            if role == "court":
                t["cme"] += h
            elif role == "conge":
                t["ca"] += h
            elif role == "arret":
                t["at"] += h
            else:
                t["autres_forfaits"] += h
        t["fer"] += d.f_h if d.f_count else 0
    k = first
    while k <= last:
        if dow_of(k) < 5 and not (k in res.days and res.days[k].ferie):
            t["ouv"] += 1
        k = add_days(k, 1)
    t["classique"] = t["h"] + t["cme"] + t["ca"] + t["at"] + t["autres_forfaits"] + t["fer"]
    return t
