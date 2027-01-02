"""Observed AP-1022K protocol; identifiers are not shared with the cloud integration."""

DOMAIN = "coway_local"
SERVICE_CODE = "002AIR007"
PROVISIONER_URL = "https://scottjg.github.io/coway-local/"
# Setup-link format. The page for format N is published under <PROVISIONER_URL>/vN/,
# so each installed release opens a page that understands its links.
# Bump it, and add web/vN/, whenever the link changes incompatibly.
SETUP_FORMAT = 1
DEFAULT_PORTS = {"http_port": 8080, "https_port": 9443, "mqtt_port": 9883}
PAIRING_SECONDS = 900
DEFAULT_PREFILTER_CYCLE = "3 weeks"
CIPHERS = "AES128-SHA256:ECDHE-RSA-AES128-GCM-SHA256:ECDHE-RSA-AES256-GCM-SHA384"

# Each entry is (request API, attribute suffix, user-visible value -> wire value).
SETTINGS = {
    "power": ("A1011", "0001", {"off": 0, "on": 1}),
    "mode": ("A1011", "0002", {"smart": 1, "sleep": 2, "eco": 6}),
    "speed": ("A1011", "0003", {"1": 1, "2": 2, "3": 3}),
    "lighting": ("A1011", "0007", {"1": 1, "2": 2, "3": 3, "4": 0}),
    # Fans whose panel light is only on or off take the same attribute.
    "panel_light": ("A1011", "0007", {"off": 0, "on": 2}),
    "timer": ("A1011", "0008", {"off": 0, "1 hour": 60, "4 hours": 240, "8 hours": 480}),
    "sensitivity": ("A1011", "000A", {"sensitive": 1, "moderate": 2, "insensitive": 3}),
    "prefilter_cycle": ("A1051", "0001", {"2 weeks": 112, "3 weeks": 168, "4 weeks": 224}),
}
# How a fan's panel light is controlled; None means decide from its reports.
LIGHT_TYPES = ("levels", "on_off")
REPLIES = {"A1011": "A1010", "A1013": "A1012", "A1051": "A1050"}
