"""Decode the A1020 measurements observed on the AP-1022K, Airmega 300S and Mighty-S."""

ATTRIBUTES = {
    "pm25": "A1020.0001",
    "pm10": "A1020.0002",
    "illuminance": "A1020.0007",
    "prefilter_remaining": "A1020.0011",
    "max2_remaining": "A1020.0012",
}
MIGHTY_S_EU_ATTRIBUTES = {
    **ATTRIBUTES,
    "prefilter_remaining": "A1020.0012",
    "max2_remaining": "A1020.0013",
}
FILTERS = {"A1020.0011", "A1020.0012", "A1020.0013"}
MEASUREMENTS = set(ATTRIBUTES.values()) | FILTERS


def decode_report(attributes: dict) -> dict[str, int | None]:
    """Keep readings by wire attribute so partial reports can reveal the layout later."""
    readings = {}
    for attribute in MEASUREMENTS.intersection(attributes):
        value = attributes[attribute]
        if type(value) is not int or value < 0:
            readings[attribute] = None
        elif attribute in FILTERS:
            readings[attribute] = 100 - value if value <= 100 else None
        else:
            readings[attribute] = value
    return readings
