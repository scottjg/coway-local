"""The additional settings captured from the original app."""

from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import EntityCategory

from .const import LIGHT_TYPES, SETTINGS
from .entity import CowayEntity, setup_devices

LABELS = {
    "timer": "Timer",
    "lighting": "Lighting level",
    "sensitivity": "Smart mode sensitivity",
    "prefilter_cycle": "Pre-filter cleaning cycle",
}


LIGHT_TYPE_OPTIONS = {"Automatic": None, "Levels": "levels", "On/off": "on_off"}
assert set(LIGHT_TYPE_OPTIONS.values()) == {None, *LIGHT_TYPES}


def light_is(service, serial, light_type):
    current = service.light_type(serial)
    return None if current is None else current == light_type


async def async_setup_entry(hass, entry, async_add_entities):
    def candidates(service, serial):
        for key in LABELS:
            # The level select is for fans with a stepped panel light; the others
            # get the switch in switch.py.
            wanted = light_is(service, serial, "levels") if key == "lighting" else True
            yield key, wanted, lambda key=key: CowaySelect(service, serial, key)
        yield "light_type", True, lambda: LightType(service, serial)

    setup_devices(hass, entry, "select", async_add_entities, candidates)


class LightType(CowayEntity, SelectEntity):
    """Overrides the guess at whether a fan's panel light has levels or is on/off."""

    _attr_name = "Panel light type"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = list(LIGHT_TYPE_OPTIONS)

    def __init__(self, service, serial):
        super().__init__(service, serial, "light_type")

    @property
    def available(self):
        return self.service.started

    @property
    def current_option(self):
        chosen = self.service.devices.get(self.serial, {}).get("light_type")
        return next((n for n, v in LIGHT_TYPE_OPTIONS.items() if v == chosen), "Automatic")

    async def async_select_option(self, option):
        try:
            await self.service.set_light_type(self.serial, LIGHT_TYPE_OPTIONS[option])
        except (OSError, ValueError) as error:
            raise HomeAssistantError(f"Could not save the panel light type: {error}") from error


class CowaySelect(CowayEntity, SelectEntity):
    def __init__(self, service, serial, key):
        super().__init__(service, serial, key)
        self.key = key
        self._attr_name = LABELS[key]
        self._attr_options = list(SETTINGS[key][2])
        if key in ("sensitivity", "prefilter_cycle"):
            self._attr_entity_category = EntityCategory.CONFIG

    @property
    def current_option(self):
        if not self.state_data:
            return None
        _, suffix, values = SETTINGS[self.key]
        wire = (
            self.state_data.prefilter_cycle
            if self.key == "prefilter_cycle"
            else self.state_data.settings.get(suffix)
        )
        return next((name for name, value in values.items() if value == wire), None)

    async def async_select_option(self, option):
        await self.set_value(self.key, option)
