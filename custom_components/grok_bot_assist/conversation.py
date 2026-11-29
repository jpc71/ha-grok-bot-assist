"""Conversation platform for Grok Bot Assist."""

from __future__ import annotations

import logging
from typing import Literal

from homeassistant.components import conversation
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_NAME, MATCH_ALL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers import intent
from homeassistant.util import ulid as ulid_util

from .const import CONF_AUTH_HEADER, CONF_WEBHOOK_URL, DEFAULT_NAME, DOMAIN, REQUEST_TIMEOUT

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Grok Bot Assist conversation entity."""
    async_add_entities([GrokBotAssistConversationEntity(config_entry)])


class GrokBotAssistConversationEntity(
    conversation.ConversationEntity, conversation.AbstractConversationAgent
):
    """Grok Bot-backed Home Assistant conversation agent."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_supported_features = conversation.ConversationEntityFeature.CONTROL

    def __init__(self, config_entry: ConfigEntry) -> None:
        """Initialize the entity."""
        super().__init__()
        self.config_entry = config_entry
        self._attr_name = config_entry.data.get(CONF_NAME, DEFAULT_NAME)
        self._attr_unique_id = f"{config_entry.entry_id}-conversation"

    async def async_added_to_hass(self) -> None:
        """Register as a conversation agent."""
        await super().async_added_to_hass()
        conversation.async_set_agent(self.hass, self.config_entry, self)

    async def async_will_remove_from_hass(self) -> None:
        """Unregister as a conversation agent."""
        conversation.async_unset_agent(self.hass, self.config_entry)
        await super().async_will_remove_from_hass()

    @property
    def supported_languages(self) -> list[str] | Literal["*"]:
        """Return supported languages."""
        return MATCH_ALL

    async def _async_handle_message(
        self,
        user_input: conversation.ConversationInput,
        chat_log: conversation.ChatLog,
    ) -> conversation.ConversationResult:
        """Process a sentence by forwarding to Grok Bot webhook."""
        conversation_id = user_input.conversation_id or ulid_util.ulid_now()

        webhook_url = self.config_entry.data[CONF_WEBHOOK_URL]
        auth_header = self.config_entry.data[CONF_AUTH_HEADER]

        payload = {
            "type": "assist_query",
            "text": user_input.text,
            "conversation_id": conversation_id,
            "language": user_input.language,
            "device_id": user_input.device_id,
            "satellite_id": user_input.satellite_id,
            "extra_system_prompt": user_input.extra_system_prompt,
        }
        headers = {
            "Authorization": auth_header if auth_header.startswith("Bearer ") else f"Bearer {auth_header}",
            "Content-Type": "application/json",
        }
        session = async_get_clientsession(self.hass)

        try:
            async with session.post(
                webhook_url, json=payload, headers=headers, timeout=REQUEST_TIMEOUT
            ) as resp:
                if resp.status >= 400:
                    error_text = await resp.text()
                    intent_response = intent.IntentResponse(language=user_input.language)
                    intent_response.async_set_error(
                        intent.IntentResponseErrorCode.FAILED_TO_HANDLE,
                        f"Grok Bot webhook error: {resp.status} {error_text[:200]}",
                    )
                    return conversation.ConversationResult(
                        response=intent_response, conversation_id=conversation_id
                    )
        except Exception as err:  # noqa: BLE001
            _LOGGER.exception("Failed to send to Grok Bot webhook")
            intent_response = intent.IntentResponse(language=user_input.language)
            intent_response.async_set_error(
                intent.IntentResponseErrorCode.FAILED_TO_HANDLE,
                f"Could not reach Grok Bot: {err}",
            )
            return conversation.ConversationResult(
                response=intent_response, conversation_id=conversation_id
            )

        # Immediate acknowledgment for voice pipeline / TTS
        ack_message = (
            "Sent to your Grok Bot. I'll notify you when it replies, "
            "or check the Grok Bot app. It can control your exposed devices."
        )
        chat_log.async_add_assistant_content_without_tools(
            conversation.AssistantContent(
                agent_id=self.entity_id or DOMAIN,
                content=ack_message,
            )
        )
        return conversation.async_get_result_from_chat_log(user_input, chat_log)
