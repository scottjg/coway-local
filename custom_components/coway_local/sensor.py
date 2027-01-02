"""Device-reported measurements and an optional last-seen diagnostic."""

from datetime import UTC, datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import LIGHT_LUX, PERCENTAGE, UnitOfDensity
from homeassistant.helpers.entity import EntityCategory

from .entity import CowayEntity, setup_devices
from .telemetry import ATTRIBUTES, MIGHTY_S_EU_ATTRIBUTES

SENSORS = (
    SensorEntityDescription(
        key="pm25",
        name="PM2.5",
        device_class=SensorDeviceClass.PM25,
        native_unit_of_measurement=UnitOfDensity.MICROGRAMS_PER_CUBIC_METER,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="pm10",
        name="PM10",
        device_class=SensorDeviceClass.PM10,
        native_unit_of_measurement=UnitOfDensity.MICROGRAMS_PER_CUBIC_METER,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="illuminance",
        name="Ambient light",
        device_class=SensorDeviceClass.ILLUMINANCE,
        native_unit_of_measurement=LIGHT_LUX,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="prefilter_remaining",
        name="Pre-filter remaining",
        icon="mdi:air-filter",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
    SensorEntityDescription(
        key="max2_remaining",
        name="MAX2 filter remaining",
        icon="mdi:air-filter",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
    ),
)


# A fan reports its air quality level under one of these settings: 000E on the
# Airmega 300S and Mighty-S, 002F (the level by PM2.5) on the AP-1022K.
AIR_QUALITY_LEVEL = ("000E", "002F")


def measurement_attribute(service, serial, key):
    if service.has_mighty_s_eu_layout(serial):
        return MIGHTY_S_EU_ATTRIBUTES[key]
    return ATTRIBUTES[key]


async def async_setup_entry(hass, entry, async_add_entities):
    def candidates(service, serial):
        for description in SENSORS:
            yield (
                description.key,
                service.reports(serial, measurement_attribute(service, serial, description.key)),
                lambda description=description: Measurement(service, serial, description),
            )
        yield (
            "air_quality_level",
            service.reports(serial, *(f"A1010.{suffix}" for suffix in AIR_QUALITY_LEVEL)),
            lambda: AirQualityLevel(service, serial),
        )
        yield "last_seen", True, lambda: LastSeen(service, serial)

    setup_devices(hass, entry, "sensor", async_add_entities, candidates)


class Measurement(CowayEntity, SensorEntity):
    def __init__(self, service, serial, description):
        super().__init__(service, serial, description.key)
        self.entity_description = description

    @property
    def native_value(self):
        state = self.state_data
        if not state:
            return None
        attribute = measurement_attribute(self.service, self.serial, self.entity_description.key)
        return state.telemetry.get(attribute)


class AirQualityLevel(CowayEntity, SensorEntity):
    """The fan's own grade of the air, 1 being the cleanest. The scale is not documented."""

    _attr_name = "Air quality level"
    _attr_icon = "mdi:air-filter"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, service, serial):
        super().__init__(service, serial, "air_quality_level")

    @property
    def native_value(self):
        settings = self.state_data.settings if self.state_data else {}
        return next((settings[s] for s in AIR_QUALITY_LEVEL if s in settings), None)


class LastSeen(CowayEntity, SensorEntity):
    _attr_name = "Last seen"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    # Every MQTT message changes this timestamp and creates an Activity entry.
    # Keep it available for troubleshooting without enabling that noise by default.
    _attr_entity_registry_enabled_default = False

    def __init__(self, service, serial):
        super().__init__(service, serial, "last_seen")

    @property
    def available(self):
        return self.service.started

    @property
    def native_value(self):
        timestamp = self.state_data.last_seen if self.state_data else None
        return datetime.fromtimestamp(timestamp, UTC) if timestamp else None
