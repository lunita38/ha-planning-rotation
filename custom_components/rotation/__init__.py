"""Rotation : heures du planning de gardes calculées depuis les calendriers."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from pathlib import Path


import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from . import engine, recopie, saisie, websocket_api
from .const import CONF_ANNEXE, CONF_GARDES, CONF_REUNIONS
from .coordinator import RotationCoordinator

PANEL_URL = "/rotation_static/rotation-panel.js"
CARD_URL = "/rotation_static/rotation-saisie-card.js"
PLATFORMS = ["sensor", "binary_sensor"]
CHUNK_DAYS = 90


def _create_fields(entity_id: str, e: dict) -> dict:
    """Champs de calendar.create_event ; début et fin dans le même fuseau (nuit qui change d'heure)."""
    f = {"entity_id": entity_id, **recopie.service_fields(e)}
    for k in ("start_date_time", "end_date_time"):
        if k in f:
            f[k] = dt_util.as_local(f[k])
    return f


def _iso(v) -> str:
    return v.isoformat() if hasattr(v, "isoformat") else str(v)


async def _fetch(hass: HomeAssistant, entity_id: str, first: date, last: date) -> list[dict]:
    """Lit un calendrier par tranches (évite les réponses trop grosses)."""
    seen, out = set(), []
    cur = first
    while cur <= last:
        nxt = min(cur + timedelta(days=CHUNK_DAYS), last + timedelta(days=1))
        resp = await hass.services.async_call(
            "calendar", "get_events",
            {"entity_id": entity_id,
             "start_date_time": datetime.combine(cur, time.min, dt_util.DEFAULT_TIME_ZONE),
             "end_date_time": datetime.combine(nxt, time.min, dt_util.DEFAULT_TIME_ZONE)},
            blocking=True, return_response=True)
        for e in resp.get(entity_id, {}).get("events", []):
            k = (e.get("uid"), e.get("summary"), str(e.get("start")), str(e.get("end")))
            if k not in seen:
                seen.add(k)
                out.append({"summary": e.get("summary"), "description": e.get("description"),
                            "location": e.get("location"), "start": str(e["start"]), "end": str(e["end"]),
                            "uid": e.get("uid"), "recurrence_id": e.get("recurrence_id")})
        cur = nxt
    return out


def _calendar_entity(hass: HomeAssistant, entity_id: str):
    try:
        from homeassistant.components.calendar import DATA_COMPONENT
        comp = hass.data[DATA_COMPONENT]
    except (ImportError, KeyError):
        comp = hass.data.get("calendar")
    ent = comp.get_entity(entity_id) if comp else None
    if ent is None:
        raise HomeAssistantError(f"Calendrier introuvable : {entity_id}")
    return ent


async def _fetch_with_uid(hass: HomeAssistant, entity_id: str, first: date, last: date) -> list[dict]:
    """Lit via l'entité (le service calendar.get_events ne renvoie pas l'identifiant des événements)."""
    ent = _calendar_entity(hass, entity_id)
    seen, out = set(), []
    cur = first
    while cur <= last:
        nxt = min(cur + timedelta(days=CHUNK_DAYS), last + timedelta(days=1))
        evs = await ent.async_get_events(
            hass, datetime.combine(cur, time.min, dt_util.DEFAULT_TIME_ZONE),
            datetime.combine(nxt, time.min, dt_util.DEFAULT_TIME_ZONE))
        for e in evs:
            k = (e.uid, e.recurrence_id, e.summary, str(e.start), str(e.end))
            if k not in seen:
                seen.add(k)
                out.append({"summary": e.summary, "description": e.description, "location": e.location,
                            "start": _iso(e.start), "end": _iso(e.end), "uid": e.uid,
                            "recurrence_id": e.recurrence_id})
        cur = nxt
    return out


async def _async_deplacer(call: ServiceCall) -> dict:
    """Supprime de la source les événements portant certains codes et les recrée dans la cible
    si elle n'a aucun événement ce jour-là."""
    hass, d = call.hass, call.data
    src = await _fetch_with_uid(hass, d["source"], d["debut"], d["fin"])
    dst = await _fetch(hass, d["cible"], d["debut"], d["fin"])
    items = recopie.plan_deplacement(src, dst, d["codes"])
    crees = supprimes = 0
    if d["ecrire"]:
        source_ent = _calendar_entity(hass, d["source"])
        for it in items:
            if it["creer"]:
                await hass.services.async_call(
                    "calendar", "create_event",
                    _create_fields(d["cible"], it["event"]), blocking=True)
                crees += 1
            if not it["uid"]:
                raise HomeAssistantError("Événement sans identifiant : suppression impossible.")
            await source_ent.async_delete_event(it["uid"], it.get("recurrence_id"))
            supprimes += 1
    return {"mode": "ecriture" if d["ecrire"] else "rapport", "trouves": len(items),
            "a_deplacer": sum(1 for i in items if i["creer"]),
            "a_supprimer_seulement": sum(1 for i in items if not i["creer"]),
            "crees": crees, "supprimes": supprimes,
            "exemples": [{"jour": _iso(i["event"]["start"])[:10], "titre": i["event"]["summary"],
                          "recreer_dans_cible": i["creer"]} for i in items[:30]]}


async def _async_recopier(call: ServiceCall) -> dict:
    hass = call.hass
    d = call.data
    first, last = d["debut"], d["fin"]
    if last < first:
        raise HomeAssistantError("La date de fin est avant la date de début.")
    deplacer = d.get("mode") == "deplacer"
    src = await (_fetch_with_uid if deplacer else _fetch)(hass, d["source"], first, last)
    dst = await _fetch(hass, d["cible"], first, last)
    p = recopie.plan(src, dst, code_apres_nuit=d.get("code_apres_nuit") or None, duree_h=d.get("duree_h"),
                     codes_exclus=d.get("codes_exclus"), codes_inclus=d.get("codes_inclus"),
                     controles=d.get("controles"), forcer=d.get("forcer"),
                     garder_details=d.get("garder_details", True), inclure_journee=d.get("inclure_journee", True))
    crees = supprimes = 0
    if d["ecrire"]:
        for e in p["a_creer"]:
            await hass.services.async_call(
                "calendar", "create_event", _create_fields(d["cible"], e), blocking=True)
            crees += 1
        if deplacer:
            # retiré de la source seulement ce qui est maintenant dans la cible
            source_ent = _calendar_entity(hass, d["source"])
            for e in p["traites"]:
                if not e.get("uid"):
                    raise HomeAssistantError("Événement sans identifiant : suppression impossible.")
                await source_ent.async_delete_event(e["uid"], e.get("recurrence_id"))
                supprimes += 1

    def brief(e):
        r = {"jour": _iso(e["start"])[:10], "titre": e["summary"], "debut": _iso(e["start"]), "fin": _iso(e["end"])}
        if e.get("raison"):
            r["raison"] = e["raison"]
        return r
    par_mois: dict[str, int] = {}
    for e in p["a_creer"]:
        par_mois[_iso(e["start"])[:7]] = par_mois.get(_iso(e["start"])[:7], 0) + 1
    return {"mode": "ecriture" if d["ecrire"] else "rapport", "source": len(src), "deja_present": p["deja_present"], "exclus": p["exclus"],
            "a_creer": len(p["a_creer"]), "crees": crees, "a_creer_par_mois": par_mois,
            "a_supprimer": len(p["traites"]) if deplacer else 0, "supprimes": supprimes,
            "suspects": [brief(e) for e in p["suspects"]],
            "exemples": [brief(e) for e in p["a_creer"][:20]]}


# ---------------------------------------------------------------- saisie

def _coordinator(hass: HomeAssistant):
    coords = hass.data.get("rotation") or {}
    if not coords:
        raise HomeAssistantError("Rotation n'est pas configurée.")
    return next(iter(coords.values()))


def _jour_entier(e: dict) -> bool:
    """Journée entière, y compris stockée minuit-minuit."""
    return not isinstance(recopie.normalize(e)["start"], datetime)


def _classer(jour_events: list[dict], regles: dict, cal_prenom: str | None = None) -> tuple[list[dict], list[dict]]:
    """Sépare les événements d'un jour en (codes connus, prénoms)."""
    codes, prenoms = [], []
    for e in jour_events:
        k = e.get("summary") or ""
        r = regles.get(engine.canon(k)) or next(
            (v for kk, v in regles.items() if kk.endswith("*") and engine.canon(k).startswith(kk[:-1])), None)
        if r is not None:
            codes.append(e)
        elif _jour_entier(e) and k.strip() and (cal_prenom is None or e.get('calendrier') == cal_prenom):
            prenoms.append(e)
    return codes, prenoms


def _calendriers_saisie(coord) -> list[str]:
    """Calendriers où l'on cherche un code déjà saisi : tous les calendriers modifiables
    (le premier calendrier de gardes d'abord) et ceux que des règles désignent."""
    c = coord._conf
    out: list[str] = []
    for cal in (c.get(CONF_GARDES) or []) + (c.get(CONF_REUNIONS) or []) + (c.get(CONF_ANNEXE) or []) + [
            r.calendrier for r in coord.settings.rules.values() if r.calendrier]:
        if cal and cal not in out:
            out.append(cal)
    return out


def _cal_prenom(coord) -> str | None:
    ids = coord._conf.get(CONF_GARDES) or []
    return ids[0] if ids else None


async def _jour(hass, coord, jour: date) -> tuple[list[dict], dict]:
    """Événements du jour dans les calendriers de saisie, avec leur calendrier d'origine."""
    out = []
    for cal in _calendriers_saisie(coord):
        for e in await _fetch_with_uid(hass, cal, jour, jour):
            if recopie._day(recopie.normalize(e)["start"]) != jour:
                continue  # événement commencé la veille (nuit)
            out.append({**e, "calendrier": cal})
    return out, coord.settings.rules


async def _creer(hass, cal: str, e: dict) -> None:
    await hass.services.async_call("calendar", "create_event", _create_fields(cal, e), blocking=True)


async def _async_saisir(call: ServiceCall) -> dict:
    hass, d = call.hass, call.data
    coord = _coordinator(hass)
    st = coord.settings
    jour, code = d["jour"], d["code"].strip()
    regle = st.rule_for(engine.canon(code), code)
    if regle is None:
        raise HomeAssistantError(f"Code inconnu : « {code} » (déclare-le dans Configurer).")
    ids = coord._conf.get(CONF_GARDES) or []
    cible = regle.calendrier or (ids[0] if ids else None)
    if not cible:
        raise HomeAssistantError("Aucun calendrier de gardes configuré.")
    events, regles = await _jour(hass, coord, jour)
    codes, prenoms = _classer(events, regles, _cal_prenom(coord))
    remplace = 0
    if d.get("remplacer"):
        # correction d'une saisie rapide : les codes du jour qui empêcheraient l'ajout sont supprimés
        def cumul(c):
            r = regles.get(engine.canon(c))
            return bool(r and r.cumulable)
        garde = []
        for e in codes:
            if engine.canon(e["summary"]) == engine.canon(code) or not (cumul(e["summary"]) or cumul(code)):
                if e.get("uid"):
                    await _calendar_entity(hass, e["calendrier"]).async_delete_event(e["uid"], e.get("recurrence_id"))
                    remplace += 1
                    continue
            garde.append(e)
        codes = garde
    err = saisie.verifier_ajout([e["summary"] for e in codes], code, regles, engine.canon)
    if err:
        raise HomeAssistantError(err)
    # horaires : donnés, sinon réglés sur la règle (journée entière ou début/fin), sinon déduits de l'historique
    mode_h, r_deb, r_fin = saisie.horaires_regle(regles.get(engine.canon(code)))
    if not (d.get("debut") and d.get("fin")) and mode_h == "journee":
        ev = {"summary": code, "start": jour, "end": jour + timedelta(days=1)}
    elif d.get("debut") and d.get("fin") or mode_h == "fixe":
        deb, fin = (d["debut"], d["fin"]) if d.get("debut") and d.get("fin") else (r_deb, r_fin)
        ev = {"summary": code, "start": datetime.combine(jour, deb, dt_util.DEFAULT_TIME_ZONE),
              "end": datetime.combine(jour, deb, dt_util.DEFAULT_TIME_ZONE)}
        ev["end"] = datetime.combine(jour, fin, dt_util.DEFAULT_TIME_ZONE)
        if fin <= deb:
            ev["end"] += timedelta(days=1)
    else:
        hist = await _fetch(hass, cible, jour - timedelta(days=365), jour)
        h = saisie.deduire_horaires(hist, engine.canon(code), engine.canon)
        if h:
            debut, duree = h
            s0 = datetime.combine(jour, debut, dt_util.DEFAULT_TIME_ZONE)
            ev = {"summary": code, "start": s0, "end": s0 + duree}
        elif any(engine.canon(x.get("summary") or "") == engine.canon(code) for x in hist):
            ev = {"summary": code, "start": jour, "end": jour + timedelta(days=1)}
        else:
            raise HomeAssistantError(f"Horaires inconnus pour « {code} » : donne début et fin.")
    await _creer(hass, cible, ev)
    prenom_ajoute = None
    if d.get("prenom"):
        if not prenoms:
            await _creer(hass, ids[0] if ids else cible, {
                "summary": d["prenom"], "description": d["prenom"], "start": jour, "end": jour + timedelta(days=1)})
            prenom_ajoute = d["prenom"]
    manque = saisie.prenom_manquant([e["summary"] for e in codes] + [code], [p["summary"] for p in prenoms]
                                    + ([d["prenom"]] if d.get("prenom") else []), regles, engine.canon)
    await coord.async_request_refresh()
    return {"cree": code, "calendrier": cible, "debut": _iso(ev["start"]), "fin": _iso(ev["end"]),
            "prenom_ajoute": prenom_ajoute, "prenom_manquant": manque, "remplaces": remplace}


async def _async_vider_jour(call: ServiceCall) -> dict:
    """Gomme : supprime les codes du jour là où ils sont écrits, et le prénom (les autres événements restent)."""
    hass, d = call.hass, call.data
    coord = _coordinator(hass)
    events, regles = await _jour(hass, coord, d["jour"])
    codes, prenoms = _classer(events, regles, _cal_prenom(coord))
    n = 0
    for e in codes + prenoms:
        if not e.get("uid"):
            continue
        await _calendar_entity(hass, e["calendrier"]).async_delete_event(e["uid"], e.get("recurrence_id"))
        n += 1
    await coord.async_request_refresh()
    return {"supprimes": n}


async def _async_prenom(call: ServiceCall) -> dict:
    hass, d = call.hass, call.data
    coord = _coordinator(hass)
    events, regles = await _jour(hass, coord, d["jour"])
    _codes, prenoms = _classer(events, regles, _cal_prenom(coord))
    for p in prenoms:
        if p.get("uid"):
            await _calendar_entity(hass, p["calendrier"]).async_delete_event(p["uid"], p.get("recurrence_id"))
    ids = coord._conf.get(CONF_GARDES) or []
    if d["prenom"].strip():
        await _creer(hass, ids[0], {"summary": d["prenom"].strip(), "description": d["prenom"].strip(),
                                    "start": d["jour"], "end": d["jour"] + timedelta(days=1)})
    await coord.async_request_refresh()
    return {"prenom": d["prenom"].strip(), "remplace": len(prenoms)}


# ------------------------------------------- événements libres (fenêtre « + », corrections)

def _calendriers_editables(coord) -> set[str]:
    """Calendriers où l'on peut écrire : tout sauf les jours fériés et vacances."""
    c = coord._conf
    return set((c.get(CONF_GARDES) or []) + (c.get(CONF_REUNIONS) or []) + (c.get(CONF_ANNEXE) or []))


def _evenement_depuis(d: dict) -> dict:
    """Événement à créer depuis la saisie (jour entier ou heures)."""
    ev = {"summary": d["summary"].strip()}
    if not ev["summary"]:
        raise HomeAssistantError("Le titre est vide.")
    if d.get("lieu"):
        ev["location"] = d["lieu"]
    if d.get("description"):
        ev["description"] = d["description"]
    jour = date.fromisoformat(d["jour"])
    if d.get("journee_entiere", True):
        fin = date.fromisoformat(d["jour_fin"]) if d.get("jour_fin") else jour
        ev["start"], ev["end"] = jour, fin + timedelta(days=1)
    else:
        deb, fin = time.fromisoformat(d["debut"]), time.fromisoformat(d["fin"])
        ev["start"] = datetime.combine(jour, deb, dt_util.DEFAULT_TIME_ZONE)
        ev["end"] = datetime.combine(jour, fin, dt_util.DEFAULT_TIME_ZONE)
        if ev["end"] <= ev["start"]:
            ev["end"] += timedelta(days=1)
    return ev


async def async_action_evenement(hass: HomeAssistant, d: dict) -> dict:
    """Ajoute, modifie (créer puis supprimer l'ancien) ou supprime un événement."""
    coord = _coordinator(hass)
    ok = _calendriers_editables(coord)
    action = d["action"]
    if action in ("ajouter", "modifier"):
        cible = d["calendrier"]
        if cible not in ok:
            raise HomeAssistantError("Ce calendrier n'est pas modifiable (jours fériés et vacances en lecture seule).")
        await _creer(hass, cible, _evenement_depuis(d))
    if action in ("modifier", "supprimer"):
        ancien = d.get("ancien_calendrier") or d["calendrier"]
        if ancien not in ok:
            raise HomeAssistantError("Cet événement n'est pas modifiable.")
        if not d.get("uid"):
            raise HomeAssistantError("Événement sans identifiant.")
        await _calendar_entity(hass, ancien).async_delete_event(d["uid"], d.get("recurrence_id"))
        for c in d.get("copies") or []:  # même événement dans une copie du calendrier
            if c["cal"] in ok and c.get("uid"):
                await _calendar_entity(hass, c["cal"]).async_delete_event(c["uid"], c.get("rid"))
    await coord.async_request_refresh()
    return {"ok": True}


async def _async_register_panel(hass: HomeAssistant) -> None:
    """Panneau « Rotation » dans le menu latéral (admin seulement)."""
    if hass.data.get("rotation_panel"):
        return
    from homeassistant.components import panel_custom
    from homeassistant.components.http import StaticPathConfig
    from homeassistant.loader import async_get_integration
    version = (await async_get_integration(hass, "rotation")).version
    path = Path(__file__).parent / "frontend" / "rotation-panel.js"
    await hass.http.async_register_static_paths([StaticPathConfig(PANEL_URL, str(path), False)])
    await panel_custom.async_register_panel(
        hass, webcomponent_name="rotation-panel", frontend_url_path="rotation",
        module_url=f"{PANEL_URL}?v={version}", sidebar_title="Rotation", sidebar_icon="mdi:calendar-sync",
        require_admin=True, config={})
    carte = Path(__file__).parent / "frontend" / "rotation-saisie-card.js"
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(carte), False)])
    from homeassistant.components.frontend import add_extra_js_url
    add_extra_js_url(hass, f"{CARD_URL}?v={version}")
    hass.data["rotation_panel"] = True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    websocket_api.async_register(hass)
    await _async_register_panel(hass)
    if not hass.services.has_service("rotation", "saisir"):
        jour = {vol.Required("jour"): vol.Coerce(date.fromisoformat)}
        hass.services.async_register(
            "rotation", "saisir", _async_saisir, supports_response=SupportsResponse.OPTIONAL,
            schema=vol.Schema({**jour, vol.Required("code"): str, vol.Optional("prenom"): str,
                               vol.Optional("remplacer", default=False): bool,
                               vol.Optional("debut"): vol.Coerce(time.fromisoformat),
                               vol.Optional("fin"): vol.Coerce(time.fromisoformat)}))
        hass.services.async_register(
            "rotation", "vider_jour", _async_vider_jour, supports_response=SupportsResponse.OPTIONAL,
            schema=vol.Schema(jour))
        hass.services.async_register(
            "rotation", "definir_prenom", _async_prenom, supports_response=SupportsResponse.OPTIONAL,
            schema=vol.Schema({**jour, vol.Required("prenom"): str}))
    if not hass.services.has_service("rotation", "deplacer_codes"):
        hass.services.async_register(
            "rotation", "deplacer_codes", _async_deplacer,
            schema=vol.Schema({
                vol.Required("source"): str, vol.Required("cible"): str, vol.Required("codes"): [str],
                vol.Required("debut"): vol.Coerce(date.fromisoformat),
                vol.Required("fin"): vol.Coerce(date.fromisoformat),
                vol.Optional("ecrire", default=False): bool}),
            supports_response=SupportsResponse.OPTIONAL)
    if not hass.services.has_service("rotation", "recopier_calendrier"):
        hass.services.async_register(
            "rotation", "recopier_calendrier", _async_recopier,
            schema=vol.Schema({
                vol.Required("source"): str, vol.Required("cible"): str,
                vol.Required("debut"): vol.Coerce(date.fromisoformat),
                vol.Required("fin"): vol.Coerce(date.fromisoformat),
                vol.Optional("ecrire", default=False): bool,
                vol.Optional("code_apres_nuit"): str,
                vol.Optional("duree_h"): vol.Coerce(float),
                vol.Optional("codes_exclus"): [str],
                vol.Optional("codes_inclus"): [str],
                vol.Optional("mode", default="copier"): vol.In(["copier", "deplacer"]),
                vol.Optional("controles"): [vol.Schema({
                    vol.Required("codes"): [str], vol.Optional("un_par_jour", default=False): bool,
                    vol.Optional("duree_h"): vol.Coerce(float), vol.Optional("apres"): str})],
                vol.Optional("forcer"): [str],
                vol.Optional("garder_details", default=True): bool,
                vol.Optional("inclure_journee", default=True): bool}),
            supports_response=SupportsResponse.OPTIONAL)
    coordinator = RotationCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    hass.data.setdefault("rotation", {})[entry.entry_id] = coordinator
    entry.async_on_unload(entry.add_update_listener(_reload))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        hass.data["rotation"].pop(entry.entry_id, None)
    return ok
