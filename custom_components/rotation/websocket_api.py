"""Commandes WebSocket pour les cartes du tableau (détail du mois, de l'année, de la grille)."""
from __future__ import annotations

import re
from datetime import date, timedelta

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from . import detail
from .const import DOMAIN


def _coordinator(hass: HomeAssistant):
    data = hass.data.get(DOMAIN) or {}
    return next(iter(data.values()), None)


@callback
def async_register(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, ws_month)
    websocket_api.async_register_command(hass, ws_year)
    websocket_api.async_register_command(hass, ws_grid)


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
