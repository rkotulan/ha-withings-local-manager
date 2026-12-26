"""One local manager per Home Assistant instance."""

import voluptuous as vol
from homeassistant import config_entries

from .const import DOMAIN


class ManagerFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Enable the local admin panel."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Explain the local scope before adding the integration."""
        self._async_abort_entries_match()
        if user_input is None:
            return self.async_show_form(step_id="user", data_schema=vol.Schema({}))
        return self.async_create_entry(title="Withings Local Manager", data={})
