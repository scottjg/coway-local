"""Push-driven entities for each independently enrolled fan."""

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN


def setup_devices(hass, entry, domain, async_add_entities, candidates):
    """Keep each fan's entities on this platform in step with what the fan reports.

    candidates(service, serial) yields (key, wanted, build) for every entity a fan
    could have. wanted is True or False once the fan's reports settle it, and None
    before that: then an entity that already exists is kept, and no new one is made.
    """
    service = entry.runtime_data
    registry = er.async_get(hass)
    added = set()

    def changed(serial=None):
        # Forget removed fans, so one that is enrolled again gets entities again.
        for item in tuple(added):
            if item[0] not in service.devices:
                added.discard(item)
        new = []
        for device_id in service.devices:
            for key, wanted, build in candidates(service, device_id):
                item = (device_id, key)
                if wanted is True:
                    existing = None
                elif wanted is False or item not in added:
                    existing = registry.async_get_entity_id(domain, DOMAIN, f"{device_id}_{key}")
                else:
                    continue
                if wanted is False:
                    added.discard(item)
                    if existing:
                        registry.async_remove(existing)
                elif item not in added and (wanted or existing):
                    added.add(item)
                    new.append(build())
        if new:
            async_add_entities(new)

    entry.async_on_unload(service.subscribe(changed))
    changed()


class CowayEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, service, serial, key):
        self.service = service
        self.serial = serial
        self._attr_unique_id = f"{serial}_{key}"

    @property
    def state_data(self):
        return self.service.states.get(self.serial)

    @property
    def available(self):
        return bool(self.service.started and self.state_data and self.state_data.online)

    @property
    def device_info(self):
        record = self.service.devices.get(self.serial, {})
        return DeviceInfo(
            identifiers={(DOMAIN, self.serial)},
            name=record.get("name", "Coway"),
            manufacturer="Coway",
            # Clears the AP-1022K label that releases up to 0.5.4 gave every fan.
            model=None,
            sw_version=self.state_data.firmware if self.state_data else None,
        )

    async def async_added_to_hass(self):
        def updated(serial):
            if serial == self.serial:
                self.async_write_ha_state()

        self.async_on_remove(self.service.subscribe(updated))

    async def set_value(self, setting, selection):
        try:
            await self.service.set(self.serial, setting, selection)
        except (TimeoutError, ConnectionError, ValueError) as error:
            raise HomeAssistantError(f"Coway command failed: {error}") from error
