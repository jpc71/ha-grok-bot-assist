"""Config flow for Grok Bot Assist."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    ACK_MODE_SILENT,
    ACK_MODE_SPOKEN,
    ACK_MODE_TONE,
    CONF_ACK_MODE,
    CONF_ACK_TEXT,
    CONF_AUTH_HEADER,
    CONF_WEBHOOK_URL,
    DEFAULT_ACK_MODE,
    DEFAULT_ACK_TEXT,
    DEFAULT_NAME,
    DOMAIN,
)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_NAME, default=DEFAULT_NAME): str,
        vol.Required(CONF_WEBHOOK_URL): str,
        vol.Required(CONF_AUTH_HEADER): str,
    }
)

OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_ACK_MODE): selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=[ACK_MODE_SPOKEN, ACK_MODE_TONE, ACK_MODE_SILENT],
                translation_key=CONF_ACK_MODE,
                mode=selector.SelectSelectorMode.LIST,
            )
        ),
        vol.Required(CONF_ACK_TEXT): str,
    }
)


class GrokBotAssistConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Grok Bot Assist."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Return the options flow.

        ``config_entry`` is supplied by Home Assistant. The step reads it from
        ``self.config_entry`` after the flow is initialized.
        """
        return GrokBotAssistOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Handle the initial step."""
        if user_input is not None:
            return self.async_create_entry(title=user_input[CONF_NAME], data=user_input)

        return self.async_show_form(step_id="user", data_schema=STEP_USER_DATA_SCHEMA)


class GrokBotAssistOptionsFlow(config_entries.OptionsFlow):
    """Edit acknowledgment behavior without re-adding the integration."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.FlowResult:
        """Choose how the satellite acknowledges a forwarded query."""
        errors: dict[str, str] = {}
        if user_input is not None:
            ack_text = str(user_input[CONF_ACK_TEXT]).strip()
            if user_input[CONF_ACK_MODE] == ACK_MODE_SPOKEN and not ack_text:
                errors[CONF_ACK_TEXT] = "ack_text_required"
            else:
                return self.async_create_entry(
                    data={
                        CONF_ACK_MODE: user_input[CONF_ACK_MODE],
                        CONF_ACK_TEXT: ack_text or DEFAULT_ACK_TEXT,
                    }
                )

        options = self.config_entry.options
        suggested = {
            CONF_ACK_MODE: options.get(CONF_ACK_MODE, DEFAULT_ACK_MODE),
            CONF_ACK_TEXT: options.get(CONF_ACK_TEXT, DEFAULT_ACK_TEXT),
        }
        if user_input is not None:
            suggested.update(user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(OPTIONS_SCHEMA, suggested),
            errors=errors,
        )
