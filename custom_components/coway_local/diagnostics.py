"""Diagnostics exclude provisioning secrets, but include each fan's reports as sent."""


async def async_get_config_entry_diagnostics(hass, entry):
    return entry.runtime_data.diagnostics()
