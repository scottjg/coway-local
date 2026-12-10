"""The panel light of fans where it is only on or off."""

from homeassistant.components.switch import SwitchEntity

from .const import SETTINGS
from .entity import CowayEntity, setup_devices
from .select import light_is

VALUES = SETTINGS["panel_light"][2]


async def async_setup_entry(hass, entry, async_add_entities):
    def candidates(service, serial):
        yield (
            "panel_light",
            light_is(service, serial, "on_off"),
            lambda: PanelLight(service, serial),
        )

    setup_devices(hass, entry, "switch", async_add_entities, candidates)


class PanelLight(CowayEntity, SwitchEntity):
    _attr_name = "Panel light"
    _attr_icon = "mdi:led-on"

    def __init__(self, service, serial):
        super().__init__(service, serial, "panel_light")

    @property
    def is_on(self):
        value = self.state_data.settings.get("0007") if self.state_data else None
        return {wire: name == "on" for name, wire in VALUES.items()}.get(value)

    async def async_turn_on(self, **kwargs):
        await self.set_value("panel_light", "on")

    async def async_turn_off(self, **kwargs):
        await self.set_value("panel_light", "off")
