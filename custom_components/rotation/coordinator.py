"""Lecture des calendriers et calcul (toutes les 10 minutes)."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import engine
from .const import CONF_ANNEXE, CONF_FERIES, CONF_GARDES, CONF_REUNIONS, SCAN_MINUTES

_LOGGER = logging.getLogger(__name__)
PAST_DAYS = 14
FUTURE_DAYS = 45


def _norm(t) -> dict:
    """calendar.get_events renvoie des chaînes ; le moteur attend {dateTime|date}."""
    t = str(t)
    return {"dateTime": t} if "T" in t else {"date": t}


class RotationCoordinator(DataUpdateCoordinator):
    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, name="rotation", update_interval=timedelta(minutes=SCAN_MINUTES))
        self.entry = entry

    @property
    def _conf(self) -> dict:
        return {**self.entry.data, **self.entry.options}

    @property
    def settings(self) -> engine.Settings:
        conf = self._conf
        d = dict(conf.get("reglages") or {})
        if conf.get("regles") is not None:
            d["rules"] = conf["regles"]
        return engine.settings_from_dict(d)

    async def async_fetch_events(self, start_day, end_day) -> list[dict]:
        """Événements de tous les calendriers configurés entre deux jours (inclus)."""
        start = datetime.combine(start_day, datetime.min.time(), dt_util.DEFAULT_TIME_ZONE)
        end = datetime.combine(end_day + timedelta(days=1), datetime.min.time(), dt_util.DEFAULT_TIME_ZONE)
        events: list[dict] = []
        for key, src in ((CONF_GARDES, "garde"), (CONF_REUNIONS, "reunion"),
                         (CONF_ANNEXE, "annexe"), (CONF_FERIES, "ferie")):
            ids = self._conf.get(key) or []
            if not ids:
                continue
            resp = await self.hass.services.async_call(
                "calendar", "get_events",
                {"entity_id": ids, "start_date_time": start, "end_date_time": end},
                blocking=True, return_response=True)
            for ent in resp.values():
                for e in ent.get("events", []):
                    events.append({"src": src, "summary": e.get("summary"), "description": e.get("description"),
                                   "location": e.get("location"),
                                   "start": _norm(e.get("start")), "end": _norm(e.get("end"))})
        return events

    async def _async_update_data(self) -> dict:
        today = dt_util.now().date()
        m_first = today.replace(day=1)
        m_last = (m_first + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        s_day = min(today - timedelta(days=PAST_DAYS), m_first - timedelta(days=8))
        e_day = max(today + timedelta(days=FUTURE_DAYS), m_last + timedelta(days=8))
        start = datetime.combine(s_day, datetime.min.time(), dt_util.DEFAULT_TIME_ZONE)
        end = datetime.combine(e_day, datetime.min.time(), dt_util.DEFAULT_TIME_ZONE)
        events: list[dict] = []
        for key, src in ((CONF_GARDES, "garde"), (CONF_REUNIONS, "reunion"),
                         (CONF_ANNEXE, "annexe"), (CONF_FERIES, "ferie")):
            ids = self._conf.get(key) or []
            if not ids:
                continue
            try:
                resp = await self.hass.services.async_call(
                    "calendar", "get_events",
                    {"entity_id": ids, "start_date_time": start, "end_date_time": end},
                    blocking=True, return_response=True)
            except Exception as err:  # noqa: BLE001
                raise UpdateFailed(f"Lecture des calendriers {ids} impossible : {err}") from err
            for ent in resp.values():
                for e in ent.get("events", []):
                    events.append({"src": src, "summary": e.get("summary"), "description": e.get("description"),
                                   "location": e.get("location"),
                                   "start": _norm(e.get("start")), "end": _norm(e.get("end"))})
        first = (s_day + timedelta(days=6)).isoformat()
        last = (e_day - timedelta(days=7)).isoformat()
        st = self.settings
        res = engine.compute(events, first, last, st)
        t = today.isoformat()
        roll_today = engine.rolling(res, t)
        windows = {engine.add_days(t, i): engine.rolling(res, engine.add_days(t, i)) for i in range(0, 15)}
        over = {k: v for k, v in windows.items() if v > st.roll_max_h + 0.001}
        peak_day = max(windows, key=windows.get)
        mf, ml = m_first.isoformat(), m_last.isoformat()
        mres = engine.compute(events, mf, ml, st)
        month = engine.month_report(mres, mf, ml)
        return {
            "month": month,
            "month_label": mf[:7],
            "seuil": st.roll_max_h,
            "roll_today": roll_today,
            "over": over,
            "peak_day": peak_day,
            "peak": windows[peak_day],
            "next_garde": engine.next_garde(res, dt_util.utcnow()),
        }
