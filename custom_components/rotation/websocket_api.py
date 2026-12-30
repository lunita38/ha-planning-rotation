"""Commandes WebSocket pour les cartes du tableau (détail du mois, de l'année, de la grille)."""
from __future__ import annotations

import re
from datetime import date, timedelta

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from dataclasses import asdict

from . import detail, engine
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


def _config(coord) -> dict:
    conf = coord._conf
    base = asdict(engine.Settings())
    reglages = {k: (conf.get("reglages") or {}).get(k, base[k]) for k in _REGLAGES}
    regles = conf.get("regles")
    if regles is None:
        regles = {k: asdict(v) for k, v in engine.DEFAULT_RULES.items()}
    full = {k: {**asdict(engine.Rule()), **v} for k, v in regles.items()}
    return {"regles": full, "reglages": reglages, "prenoms": list(conf.get("prenoms") or []),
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
    vol.Optional("calendriers"): dict, vol.Optional("prenoms"): [str]})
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
    if "prenoms" in msg:
        opts["prenoms"] = sorted({p.strip() for p in msg["prenoms"] if p.strip()})
    hass.config_entries.async_update_entry(coord.entry, options=opts)
    connection.send_result(msg["id"], {"ok": True})
