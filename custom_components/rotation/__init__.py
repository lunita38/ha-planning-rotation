"""Rotation : heures du planning de gardes calculées depuis les calendriers."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from . import recopie, websocket_api
from .coordinator import RotationCoordinator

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
    src = await _fetch(hass, d["source"], first, last)
    dst = await _fetch(hass, d["cible"], first, last)
    p = recopie.plan(src, dst, code_apres_nuit=d.get("code_apres_nuit") or None, duree_h=d.get("duree_h"),
                     codes_exclus=d.get("codes_exclus"))
    crees = 0
    if d["ecrire"]:
        for e in p["a_creer"]:
            await hass.services.async_call(
                "calendar", "create_event", _create_fields(d["cible"], e), blocking=True)
            crees += 1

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
            "suspects": [brief(e) for e in p["suspects"]],
            "exemples": [brief(e) for e in p["a_creer"][:20]]}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    websocket_api.async_register(hass)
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
                vol.Optional("codes_exclus"): [str]}),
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
