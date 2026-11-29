"""Conversation platform for Grok Bot Assist."""

from __future__ import annotations

import asyncio
import logging
from typing import Literal

import aiohttp

from homeassistant.components import conversation
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_NAME, MATCH_ALL
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
)
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    ACK_MODE_SILENT,
    ACK_MODE_TONE,
    ACK_MODES,
    ACK_TONE_IDLE_TIMEOUT,
    ACK_TONE_MEDIA_ID,
    ACK_TONE_SETTLE_SECONDS,
    ASSIST_SATELLITE_ANNOUNCE_SERVICE,
    ASSIST_SATELLITE_DOMAIN,
    CONF_ACK_MODE,
    CONF_ACK_TEXT,
    CONF_AUTH_HEADER,
    CONF_WEBHOOK_URL,
    DEFAULT_ACK_MODE,
    DEFAULT_ACK_TEXT,
    DEFAULT_NAME,
    DOMAIN,
    REQUEST_TIMEOUT,
    SATELLITE_STATE_IDLE,
)

_LOGGER = logging.getLogger(__name__)

_WEBHOOK_TIMEOUT = aiohttp.ClientTimeout(total=REQUEST_TIMEOUT)
_ERROR_BODY_LIMIT = 200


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
        """Register the agent for config-entry id lookups.

        The agent picker lists this entity by its entity id. Registering with
        the agent manager is still required: a pipeline that stored the config
        entry id (no dot in the id) is resolved there. The picker skips manager
        entries that are already conversation entities, so this is not a second
        row. Core agents (Ollama, OpenAI) still do the same on current 2026.x.
        """
        await super().async_added_to_hass()
        conversation.async_set_agent(self.hass, self.config_entry, self)

    async def async_will_remove_from_hass(self) -> None:
        """Unregister the config-entry id lookup."""
        conversation.async_unset_agent(self.hass, self.config_entry)
        await super().async_will_remove_from_hass()

    @property
    def supported_languages(self) -> list[str] | Literal["*"]:
        """Return supported languages."""
        return MATCH_ALL

    def _ack_mode(self) -> str:
        """Return the configured acknowledgment mode, falling back to spoken."""
        mode = self.config_entry.options.get(CONF_ACK_MODE, DEFAULT_ACK_MODE)
        if mode not in ACK_MODES:
            return DEFAULT_ACK_MODE
        return mode

    def _ack_text(self) -> str:
        """Return the spoken acknowledgment, falling back when unset or blank."""
        text = self.config_entry.options.get(CONF_ACK_TEXT, DEFAULT_ACK_TEXT)
        if not isinstance(text, str) or not text.strip():
            return DEFAULT_ACK_TEXT
        return text.strip()

    async def _async_handle_message(
        self,
        user_input: conversation.ConversationInput,
        chat_log: conversation.ChatLog,
    ) -> conversation.ConversationResult:
        """Forward the query, then acknowledge without waiting for the bot."""
        conversation_id = chat_log.conversation_id
        satellite_id = _resolve_satellite_id(
            self.hass, user_input.device_id, user_input.satellite_id
        )
        payload = {
            "type": "assist_query",
            "source": "home_assistant",
            "text": user_input.text,
            "conversation_id": conversation_id,
            "language": user_input.language,
            "device_id": user_input.device_id,
            "satellite_id": satellite_id,
            "agent_id": self.entity_id,
            "area": _resolve_area_name(self.hass, user_input.device_id, satellite_id),
            "extra_system_prompt": user_input.extra_system_prompt,
        }
        # The webhook accepts the query and the bot answers later. Do not await
        # it here: a slow endpoint would hold the satellite in "processing".
        self.config_entry.async_create_background_task(
            self.hass,
            self._async_post_webhook(payload),
            f"{DOMAIN} webhook {conversation_id}",
        )

        mode = self._ack_mode()
        if mode == ACK_MODE_TONE and satellite_id:
            self.config_entry.async_create_background_task(
                self.hass,
                self._async_play_ack_tone(satellite_id),
                f"{DOMAIN} ack tone {conversation_id}",
            )
            speech = ""
        elif mode in (ACK_MODE_TONE, ACK_MODE_SILENT):
            # Tone with nowhere to play it (typed Assist) is silence.
            speech = ""
        else:
            speech = self._ack_text()

        chat_log.async_add_assistant_content_without_tools(
            conversation.AssistantContent(
                agent_id=self.entity_id or DOMAIN,
                content=speech,
            )
        )
        return conversation.async_get_result_from_chat_log(user_input, chat_log)

    async def _async_post_webhook(self, payload: dict[str, object]) -> None:
        """POST the query. Failures are logged; the spoken ack already returned."""
        webhook_url = self.config_entry.data[CONF_WEBHOOK_URL]
        auth_header = self.config_entry.data[CONF_AUTH_HEADER]
        if not isinstance(auth_header, str):
            auth_header = str(auth_header)
        headers = {
            "Authorization": (
                auth_header
                if auth_header.startswith("Bearer ")
                else f"Bearer {auth_header}"
            ),
            "Content-Type": "application/json",
        }
        session = async_get_clientsession(self.hass)
        try:
            async with session.post(
                webhook_url,
                json=payload,
                headers=headers,
                timeout=_WEBHOOK_TIMEOUT,
            ) as resp:
                if resp.status >= 400:
                    body = (await resp.text())[:_ERROR_BODY_LIMIT].replace("\n", " ")
                    _LOGGER.error(
                        "Grok Bot webhook returned HTTP %s: %s",
                        resp.status,
                        body,
                    )
                    return
                await resp.read()
        except TimeoutError:
            _LOGGER.error(
                "Grok Bot webhook timed out after %s seconds", REQUEST_TIMEOUT
            )
        except aiohttp.ClientError as err:
            _LOGGER.error("Grok Bot webhook request failed: %s", err)
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Grok Bot webhook request failed")

    async def _async_play_ack_tone(self, satellite_id: str) -> None:
        """Play the Assist preannounce chime once the pipeline has released.

        A conversation result cannot ask the pipeline to play the built-in
        acknowledge beep. That substitution is only for the Home Assistant
        agent when a local intent's targets are all in the satellite's area.
        Empty speech skips TTS instead, which is what returns the satellite
        to idle. After that, ``assist_satellite.announce`` plays
        ``preannounce.mp3`` as the announcement itself (``preannounce`` is
        false so the chime is not played twice).
        """
        # Yield so this pipeline can emit RUN_END before we look at the state.
        # announce() cancels a pipeline that is still running.
        await asyncio.sleep(0)
        if not await _async_wait_for_satellite_idle(self.hass, satellite_id):
            return
        await asyncio.sleep(ACK_TONE_SETTLE_SECONDS)
        state = self.hass.states.get(satellite_id)
        if state is None or state.state != SATELLITE_STATE_IDLE:
            _LOGGER.debug(
                "Satellite %s is %s after the pipeline settled; skipping ack tone",
                satellite_id,
                None if state is None else state.state,
            )
            return
        if not self.hass.services.has_service(
            ASSIST_SATELLITE_DOMAIN, ASSIST_SATELLITE_ANNOUNCE_SERVICE
        ):
            _LOGGER.warning(
                "assist_satellite.announce is unavailable; skipping ack tone on %s",
                satellite_id,
            )
            return
        try:
            await self.hass.services.async_call(
                ASSIST_SATELLITE_DOMAIN,
                ASSIST_SATELLITE_ANNOUNCE_SERVICE,
                {
                    "entity_id": satellite_id,
                    "media_id": ACK_TONE_MEDIA_ID,
                    "preannounce": False,
                },
                blocking=True,
            )
        except HomeAssistantError as err:
            _LOGGER.error(
                "Could not play acknowledgment tone on %s: %s", satellite_id, err
            )
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Could not play acknowledgment tone on %s", satellite_id)


def _resolve_satellite_id(
    hass: HomeAssistant, device_id: str | None, satellite_id: str | None
) -> str | None:
    """Use the passed satellite, or the device's assist_satellite entity."""
    if satellite_id:
        return satellite_id
    if not device_id:
        return None
    registry = er.async_get(hass)
    matches = [
        entry.entity_id
        for entry in er.async_entries_for_device(
            registry, device_id, include_disabled_entities=False
        )
        if entry.domain == ASSIST_SATELLITE_DOMAIN
    ]
    if not matches:
        return None
    if len(matches) > 1:
        _LOGGER.debug(
            "Device %s has %s assist satellites; using %s",
            device_id,
            len(matches),
            matches[0],
        )
    return matches[0]


def _resolve_area_name(
    hass: HomeAssistant, device_id: str | None, satellite_id: str | None
) -> str | None:
    """Return the originating device's area name, if it has one."""
    entity_registry = er.async_get(hass)
    device_registry = dr.async_get(hass)
    area_registry = ar.async_get(hass)

    resolved_device_id = device_id
    entity_area_id: str | None = None
    if satellite_id and (entity := entity_registry.async_get(satellite_id)):
        entity_area_id = entity.area_id
        resolved_device_id = resolved_device_id or entity.device_id

    area_id: str | None = None
    if resolved_device_id and (device := device_registry.async_get(resolved_device_id)):
        get_effective = getattr(dr, "async_get_effective_area_id", None)
        if get_effective is not None:
            area_id = get_effective(hass, device)
        else:
            area_id = device.area_id
    if area_id is None:
        area_id = entity_area_id
    if area_id is None:
        return None
    area = area_registry.async_get_area(area_id)
    if area is None:
        return None
    return area.name


async def _async_wait_for_satellite_idle(
    hass: HomeAssistant, satellite_id: str
) -> bool:
    """Wait until the satellite is idle, or give up so we do not cancel a run."""
    deadline = asyncio.get_running_loop().time() + ACK_TONE_IDLE_TIMEOUT
    while True:
        state = hass.states.get(satellite_id)
        if state is None:
            _LOGGER.debug(
                "Satellite %s is no longer registered; skipping ack tone",
                satellite_id,
            )
            return False
        if state.state == SATELLITE_STATE_IDLE:
            return True
        if asyncio.get_running_loop().time() >= deadline:
            _LOGGER.warning(
                "Satellite %s stayed %s; skipping ack tone so its pipeline is not cancelled",
                satellite_id,
                state.state,
            )
            return False
        await asyncio.sleep(0.05)
