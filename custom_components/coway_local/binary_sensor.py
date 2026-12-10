"""Broker connection availability, and the alerts a fan reports."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.helpers.entity import EntityCategory

from .entity import CowayEntity, setup_devices

# Entity key: (setting suffix, name, device class, diagnostic).
FLAGS = {
    "prefilter_alert": ("0018", "Pre-filter alert", BinarySensorDeviceClass.PROBLEM, False),
    "max2_alert": ("0019", "MAX2 filter alert", BinarySensorDeviceClass.PROBLEM, False),
    "cover": ("0021", "Cover", BinarySensorDeviceClass.OPENING, True),
    "cover_2": ("0022", "Second cover", BinarySensorDeviceClass.OPENING, True),
}


async def async_setup_entry(hass, entry, async_add_entities):
    def candidates(service, serial):
        yield "connection", True, lambda: Connection(service, serial)
        for key, (suffix, *_) in FLAGS.items():
            yield (
                key,
                service.reports(serial, f"A1010.{suffix}"),
                lambda key=key: Flag(service, serial, key),
            )

    setup_devices(hass, entry, "binary_sensor", async_add_entities, candidates)


class Connection(CowayEntity, BinarySensorEntity):
    _attr_name = "Connection"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, service, serial):
        super().__init__(service, serial, "connection")

    @property
    def available(self):
        return self.service.started

    @property
    def is_on(self):
        return bool(self.state_data and self.state_data.online)


class Flag(CowayEntity, BinarySensorEntity):
    def __init__(self, service, serial, key):
        super().__init__(service, serial, key)
        self.suffix, self._attr_name, self._attr_device_class, diagnostic = FLAGS[key]
        if diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def is_on(self):
        value = self.state_data.settings.get(self.suffix) if self.state_data else None
        return None if value is None else bool(value)
