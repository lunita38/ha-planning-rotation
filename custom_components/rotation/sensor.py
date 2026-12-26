from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfTime
from homeassistant.helpers.update_coordinator import CoordinatorEntity


async def async_setup_entry(hass, entry, async_add_entities):
    c = hass.data["rotation"][entry.entry_id]
    async_add_entities([Roll7(c, entry), NextGarde(c, entry), *[MonthSensor(c, entry, *spec) for spec in MONTH_SPECS]])


class _Base(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, key):
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_{key}"


class Roll7(_Base, SensorEntity):
    _attr_name = "Heures sur 7 jours glissants"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry, "roll7")

    @property
    def native_value(self):
        return round(self.coordinator.data["roll_today"], 2)

    @property
    def extra_state_attributes(self):
        d = self.coordinator.data
        return {"seuil": d["seuil"], "pic_14_jours": round(d["peak"], 2), "pic_le": d["peak_day"]}


class NextGarde(_Base, SensorEntity):
    _attr_name = "Prochaine garde"
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator, entry):
        super().__init__(coordinator, entry, "next_garde")

    @property
    def native_value(self):
        g = self.coordinator.data["next_garde"]
        return g.start if g else None

    @property
    def extra_state_attributes(self):
        g = self.coordinator.data["next_garde"]
        return {"code": g.summary, "fin": g.end.isoformat()} if g else {}


# (clé, nom, unité/None, clé du rapport, attributs en liste)
MONTH_SPECS = [
    ("m_heures", "Heures du mois", "h", "heures"),
    ("m_primes", "Primes du mois", "h", "primes"),
    ("m_nuit", "Primes de nuit du mois", "h", "nuit"),
    ("m_weekend", "Primes de week-end du mois", "h", "weekend"),
    ("m_annexe", "Heures annexes du mois", "h", "annexe"),
    ("m_theorique", "Heures théoriques du mois", "h", "theorique"),
    ("m_ecart", "Écart du mois avec le théorique", "h", "ecart"),
    ("m_mercredis", "Mercredis travaillés du mois", None, "mercredis"),
    ("m_vendredis", "Vendredis de nuit du mois", None, "vendredis_nuit"),
    ("m_we_complets", "Week-ends complets du mois", None, "weekends_complets"),
    ("m_we_incomplets", "Week-ends incomplets du mois", None, "weekends_incomplets"),
]


class MonthSensor(_Base, SensorEntity):
    """Un chiffre du mois en cours (les listes de jours sont dans les attributs)."""

    def __init__(self, coordinator, entry, key, name, unit, field):
        super().__init__(coordinator, entry, key)
        self._attr_name = name
        self._field = field
        if unit:
            self._attr_native_unit_of_measurement = unit
            self._attr_device_class = SensorDeviceClass.DURATION
            self._attr_suggested_display_precision = 2
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self):
        v = self.coordinator.data["month"][self._field]
        return len(v) if isinstance(v, list) else round(v, 2)

    @property
    def extra_state_attributes(self):
        m = self.coordinator.data["month"]
        v = m[self._field]
        attrs = {"mois": self.coordinator.data["month_label"]}
        if isinstance(v, list):
            attrs["jours"] = v
        if self._field == "mercredis":
            attrs["description"] = "Garde commençant un mercredi entre 7 h et 23 h 30"
        if self._field == "weekends_complets":
            attrs["gardes_de_week_end"] = m["weekend_gardes"]
        if self._field == "theorique":
            attrs["jours_ouvres"] = m["jours_ouvres"]
        return attrs
