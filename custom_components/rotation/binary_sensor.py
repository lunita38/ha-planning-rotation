from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Alerte60(hass.data["rotation"][entry.entry_id], entry)])


class Alerte60(CoordinatorEntity, BinarySensorEntity):
    _attr_has_entity_name = True
    _attr_name = "Alerte heures sur 7 jours"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator, entry):
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_alerte60"

    @property
    def is_on(self):
        return bool(self.coordinator.data["over"])

    @property
    def extra_state_attributes(self):
        over = self.coordinator.data["over"]
        return {"seuil": self.coordinator.data["seuil"],
                "fenetres_se_terminant": {k: round(v, 2) for k, v in over.items()}}
