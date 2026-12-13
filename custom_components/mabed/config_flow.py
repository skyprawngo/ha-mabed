import re

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector

from . import DOMAIN


class MaBedFlow(config_entries.ConfigFlow, domain=DOMAIN):
    async def async_step_user(self, user_input=None):
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        errors = {}
        if user_input is not None:
            if re.fullmatch(r"[a-zA-Z0-9]{32}", user_input["token"]):
                return self.async_create_entry(title="Ma Bed", data=user_input)
            errors["token"] = "invalid_token"
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required("token"): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
                vol.Required("port", default=8080): vol.All(vol.Coerce(int), vol.Range(min=1024, max=65535)),
            }),
            errors=errors,
        )
