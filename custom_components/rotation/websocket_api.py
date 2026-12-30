"""Commandes WebSocket pour les cartes du tableau (détail du mois, de l'année, de la grille)."""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from dataclasses import asdict

from . import detail, engine, recopie, saisie
from .const import CONF_ANNEXE, CONF_FERIES, CONF_GARDES, CONF_REUNIONS, DOMAIN


def _coordinator(hass: HomeAssistant):
    data = hass.data.get(DOMAIN) or {}
    return next(iter(data.values()), None)


@callback
def async_register(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_month)
    websocket_api.async_register_command(hass, ws_year)
    websocket_api.async_register_command(hass, ws_grid)
    websocket_api.async_register_command(hass, ws_config_get)
    websocket_api.async_register_command(hass, ws_config_set)
    websocket_api.async_register_command(hass, ws_saisie_data)
    websocket_api.async_register_command(hass, ws_saisie_action)
    websocket_api.async_register_command(hass, ws_recopie)


@websocket_api.websocket_command({vol.Required("type"): "rotation/month", vol.Required("month"): str})
@websocket_api.async_response
async def ws_month(hass, connection, msg):
    coord = _coordinator(hass)
    if coord is None:
        connection.send_error(msg["id"], "not_loaded", "Rotation n'est pas configurée")
        return
    if not re.fullmatch(r"\d{4}-\d{2}", msg["month"]):
        connection.send_error(msg["id"], "invalid_format", "Mois attendu : AAAA-MM")
        return
    first = date.fromisoformat(msg["month"] + "-01")
    last = (first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
    try:
        events = await coord.async_fetch_events(first - timedelta(days=8), last + timedelta(days=8))
    except Exception as err:  # noqa: BLE001
        connection.send_error(msg["id"], "calendar_error", str(err))
        return
    connection.send_result(msg["id"], detail.month_detail(events, first.isoformat(), last.isoformat(), coord.settings))


@websocket_api.websocket_command({vol.Required("type"): "rotation/year", vol.Required("year"): vol.All(int, vol.Range(min=2000, max=2100))})
@websocket_api.async_response
async def ws_year(hass, connection, msg):
    coord = _coordinator(hass)
    if coord is None:
        connection.send_error(msg["id"], "not_loaded", "Rotation n'est pas configurée")
        return
    year = msg["year"]
    try:
        events = await coord.async_fetch_events(date(year, 1, 1) - timedelta(days=8), date(year, 12, 31) + timedelta(days=8))
    except Exception as err:  # noqa: BLE001
        connection.send_error(msg["id"], "calendar_error", str(err))
        return
    connection.send_result(msg["id"], detail.year_detail(events, year, coord.settings))


@websocket_api.websocket_command({vol.Required("type"): "rotation/grid", vol.Required("start"): str, vol.Required("end"): str})
@websocket_api.async_response
async def ws_grid(hass, connection, msg):
    """Événements entre deux jours (AAAA-MM-JJ) pour la grille du planning."""
    coord = _coordinator(hass)
    if coord is None:
        connection.send_error(msg["id"], "not_loaded", "Rotation n'est pas configurée")
        return
    try:
        start, end = date.fromisoformat(msg["start"]), date.fromisoformat(msg["end"])
        if (end - start).days > 120:
            raise ValueError("période trop longue")
        events = await coord.async_fetch_events(start, end)
    except ValueError as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return
    except Exception as err:  # noqa: BLE001
        connection.send_error(msg["id"], "calendar_error", str(err))
        return
    connection.send_result(msg["id"], detail.grid_events(events))


_CAL_KEYS = {"gardes": CONF_GARDES, "reunions": CONF_REUNIONS, "annexe": CONF_ANNEXE, "feries": CONF_FERIES}
_REGLAGES = ("ferie_h", "ferie_weekend", "theo_h", "roll_max_h", "week_max_h", "max_h", "night_from", "night_to")


_PALETTE_CAL = ["#4f8cff", "#26a69a", "#ab47bc", "#ef6c00", "#7cb342", "#5c6bc0", "#d81b60", "#00acc1"]


def _couleurs_cal(coord) -> dict:
    """Couleur de chaque calendrier : choisie dans le panneau, sinon automatique."""
    c = coord._conf
    cals: list[str] = []
    for k in (CONF_GARDES, CONF_REUNIONS, CONF_ANNEXE, CONF_FERIES):
        for e in c.get(k) or []:
            if e not in cals:
                cals.append(e)
    perso = {k: v for k, v in (c.get("couleurs_cal") or {}).items() if isinstance(v, str) and v}
    return {e: perso.get(e) or _PALETTE_CAL[i % len(_PALETTE_CAL)] for i, e in enumerate(cals)}


def _modeles_valides(brut) -> dict:
    """Semaines types : {nom: [{d: 0-6, summary, cal, all_day, debut, fin, span, prenom}]}, nettoyées."""
    out: dict = {}
    if not isinstance(brut, dict):
        return out
    for nom, items in list(brut.items())[:30]:
        if not isinstance(items, list):
            continue
        propres = []
        for it in items[:100]:
            try:
                d = int(it["d"])
                summary = str(it["summary"]).strip()[:120]
            except (KeyError, TypeError, ValueError):
                continue
            if not 0 <= d <= 6 or not summary:
                continue
            hhmm = lambda v: engine._hhmm(v)  # noqa: E731
            propres.append({"d": d, "summary": summary, "cal": str(it.get("cal") or ""),
                            "all_day": bool(it.get("all_day")), "debut": hhmm(it.get("debut")), "fin": hhmm(it.get("fin")),
                            "span": max(1, min(int(it.get("span") or 1), 7)) if str(it.get("span") or "1").isdigit() else 1,
                            "prenom": bool(it.get("prenom"))})
        if propres:
            out[str(nom).strip()[:40] or "Semaine type"] = propres
    return out


def _config(coord) -> dict:
    conf = coord._conf
    base = asdict(engine.Settings())
    reglages = {k: (conf.get("reglages") or {}).get(k, base[k]) for k in _REGLAGES}
    regles = conf.get("regles")
    if regles is None:
        regles = {k: asdict(v) for k, v in engine.DEFAULT_RULES.items()}
    full = {k: {**asdict(engine.Rule()), **v} for k, v in regles.items()}
    return {"regles": full, "reglages": reglages, "prenoms": list(conf.get("prenoms") or []),
            "couleurs_cal": _couleurs_cal(coord),
            "calendriers": {k: list(conf.get(c) or []) for k, c in _CAL_KEYS.items()}}


@websocket_api.websocket_command({vol.Required("type"): "rotation/config_get"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_config_get(hass, connection, msg):
    """Réglages complets pour le panneau Rotation."""
    coord = _coordinator(hass)
    if coord is None:
        connection.send_error(msg["id"], "not_loaded", "Rotation n'est pas configurée")
        return
    connection.send_result(msg["id"], _config(coord))


@websocket_api.websocket_command({
    vol.Required("type"): "rotation/config_set",
    vol.Optional("regles"): dict, vol.Optional("reglages"): dict,
    vol.Optional("calendriers"): dict, vol.Optional("prenoms"): [str],
    vol.Optional("couleurs_cal"): dict, vol.Optional("modeles"): dict})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_config_set(hass, connection, msg):
    """Enregistre une partie des réglages (mêmes options que « Configurer »)."""
    coord = _coordinator(hass)
    if coord is None:
        connection.send_error(msg["id"], "not_loaded", "Rotation n'est pas configurée")
        return
    opts = dict(coord.entry.options)
    if "regles" in msg:
        try:
            engine.settings_from_dict({"rules": msg["regles"]})
        except (ValueError, TypeError, AttributeError) as err:
            connection.send_error(msg["id"], "invalid_format", str(err))
            return
        opts["regles"] = msg["regles"]
    if "reglages" in msg:
        cur = dict((coord._conf.get("reglages") or {}))
        cur.update({k: v for k, v in msg["reglages"].items() if k in _REGLAGES})
        opts["reglages"] = cur
    if "calendriers" in msg:
        for k, c in _CAL_KEYS.items():
            if k in msg["calendriers"]:
                opts[c] = [str(x) for x in msg["calendriers"][k]]
        if not (opts.get(CONF_GARDES) or coord._conf.get(CONF_GARDES)):
            connection.send_error(msg["id"], "invalid_format", "Il faut au moins un calendrier de gardes.")
            return
    if "modeles" in msg:
        opts["modeles"] = _modeles_valides(msg["modeles"])
    if "couleurs_cal" in msg:
        opts["couleurs_cal"] = {str(k): str(v) for k, v in msg["couleurs_cal"].items()
                                if re.fullmatch(r"#[0-9A-Fa-f]{6}", str(v))}
    if "prenoms" in msg:
        opts["prenoms"] = sorted({p.strip() for p in msg["prenoms"] if p.strip()})
    hass.config_entries.async_update_entry(coord.entry, options=opts)
    connection.send_result(msg["id"], {"ok": True})


@websocket_api.websocket_command({vol.Required("type"): "rotation/saisie_data", vol.Required("start"): str, vol.Required("end"): str})
@websocket_api.async_response
async def ws_saisie_data(hass, connection, msg):
    """Événements modifiables (avec identifiant), palette des codes, prénoms et jours où un prénom manque."""
    from . import _calendriers_editables, _fetch_with_uid
    coord = _coordinator(hass)
    if coord is None:
        connection.send_error(msg["id"], "not_loaded", "Rotation n'est pas configurée")
        return
    try:
        start, end = date.fromisoformat(msg["start"]), date.fromisoformat(msg["end"])
        if (end - start).days > 70:
            raise ValueError("période trop longue")
        editables = _calendriers_editables(coord)
        events, garde_events, vus = [], [], {}
        premier = (coord._conf.get(CONF_GARDES) or [None])[0]
        for kind, key in (("garde", CONF_GARDES), ("reunion", CONF_REUNIONS), ("annexe", CONF_ANNEXE), ("ferie", CONF_FERIES)):
            for cal in coord._conf.get(key) or []:
                for e in await _fetch_with_uid(hass, cal, start, end):
                    n = recopie.normalize(e)
                    cle = ((e["summary"] or "").strip().casefold(), str(n["start"]), str(n["end"]))
                    if cle in vus:  # même événement dans une copie du calendrier : on garde la trace pour l'effacer aussi
                        vus[cle]["copies"].append({"cal": cal, "uid": e["uid"], "rid": e.get("recurrence_id")})
                        continue
                    jour_entier = not isinstance(n["start"], datetime)
                    item = {"uid": e["uid"], "rid": e.get("recurrence_id"), "cal": cal, "kind": kind,
                            "editable": cal in editables, "summary": e["summary"], "location": e.get("location"),
                            "start": str(e["start"]), "end": str(e["end"]), "all_day": jour_entier,
                            "jour": recopie._day(n["start"]).isoformat(), "prenom_ok": cal == premier}
                    item["copies"] = []
                    vus[cle] = item
                    events.append(item)
                    if kind == "garde" and cal == premier:
                        garde_events.append(e)
    except ValueError as err:
        connection.send_error(msg["id"], "invalid_format", str(err))
        return
    except Exception as err:  # noqa: BLE001
        connection.send_error(msg["id"], "calendar_error", str(err))
        return
    st = coord.settings
    manque = saisie.jours_prenom_manquant(garde_events, lambda t: st.rule_for(engine.canon(t), t), engine.canon)
    manque = [j for j in manque if msg["start"] <= j <= msg["end"]]
    cfg = _config(coord)
    noms = {}
    for cal in editables | {c for k in (CONF_FERIES,) for c in (coord._conf.get(k) or [])}:
        s = hass.states.get(cal)
        noms[cal] = (s.name if s else cal)
    cal_groupes = {"gardes": coord._conf.get(CONF_GARDES) or [], "reunions": coord._conf.get(CONF_REUNIONS) or [],
                   "annexe": coord._conf.get(CONF_ANNEXE) or []}
    couleurs = _couleurs_cal(coord)
    connection.send_result(msg["id"], {"events": events, "regles": cfg["regles"], "prenoms": cfg["prenoms"], "couleurs": couleurs,
                                       "manque": manque, "calendriers": cal_groupes, "noms": noms,
                                       "modeles": _modeles_valides(coord._conf.get("modeles") or {})})


@websocket_api.websocket_command({
    vol.Required("type"): "rotation/saisie_action",
    vol.Required("action"): vol.In(["saisir", "vider", "prenom", "ajouter", "modifier", "supprimer"]),
    vol.Optional("jour"): str, vol.Optional("code"): str, vol.Optional("remplacer"): bool, vol.Optional("prenom"): str,
    vol.Optional("debut"): str, vol.Optional("fin"): str, vol.Optional("summary"): str,
    vol.Optional("calendrier"): str, vol.Optional("ancien_calendrier"): str, vol.Optional("uid"): str,
    vol.Optional("recurrence_id"): vol.Any(str, None), vol.Optional("journee_entiere"): bool,
    vol.Optional("jour_fin"): str, vol.Optional("lieu"): str, vol.Optional("description"): str, vol.Optional("copies"): list})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_saisie_action(hass, connection, msg):
    """Écritures de la carte de saisie (réservées aux administrateurs)."""
    from . import async_action_evenement
    from homeassistant.exceptions import HomeAssistantError
    a = msg["action"]
    try:
        if a in ("saisir", "vider", "prenom"):
            service = {"saisir": "saisir", "vider": "vider_jour", "prenom": "definir_prenom"}[a]
            data = {"jour": msg["jour"]}
            for k in ("code", "prenom", "debut", "fin"):
                if msg.get(k):
                    data[k] = msg[k]
            if msg.get("remplacer") and a == "saisir":
                data["remplacer"] = True
            if a == "prenom":
                data["prenom"] = msg.get("prenom", "")
            res = await hass.services.async_call("rotation", service, data, blocking=True, return_response=True)
        else:
            res = await async_action_evenement(hass, dict(msg))
    except (HomeAssistantError, vol.Invalid, ValueError, KeyError) as err:
        connection.send_error(msg["id"], "action_failed", str(err))
        return
    connection.send_result(msg["id"], res)


@websocket_api.websocket_command({
    vol.Required("type"): "rotation/recopie",
    vol.Required("source"): str, vol.Required("cible"): str,
    vol.Required("debut"): str, vol.Required("fin"): str,
    vol.Optional("ecrire", default=False): bool,
    vol.Optional("options", default={}): dict})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_recopie(hass, connection, msg):
    """Rapport ou recopie entre deux calendriers (onglet Recopie du panneau) : même logique que le service."""
    from homeassistant.exceptions import HomeAssistantError
    data = {**msg["options"], "source": msg["source"], "cible": msg["cible"], "debut": msg["debut"],
            "fin": msg["fin"], "ecrire": msg["ecrire"]}
    try:
        res = await hass.services.async_call("rotation", "recopier_calendrier", data, blocking=True, return_response=True)
    except (HomeAssistantError, vol.Invalid, ValueError) as err:
        connection.send_error(msg["id"], "action_failed", str(err))
        return
    connection.send_result(msg["id"], res)
