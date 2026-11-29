# Grok Bot Assist for Home Assistant

Custom Home Assistant integration that adds a **conversation agent** for Assist pipelines, forwarding voice/text queries to your **Grok Bot** via a routine webhook.

Your Grok Bot (with Home Assistant MCP / Device control connector) can then reason, answer, and control the devices you have exposed to Assist.

## Why this exists

Grok Bots are powerful long-lived agents with memory, tools, and connectors (including Home Assistant MCP for device control). Home Assistant Assist pipelines expect a synchronous conversation agent that returns text for TTS. This integration bridges the two:

1. Assist (STT) → this conversation agent
2. Agent POSTs the query to your Grok Bot routine webhook
3. Agent immediately returns a short acknowledgment so the voice pipeline can speak it
4. Grok Bot processes asynchronously (using its HA connector to read/control devices) and can reply via notifications, the app, or a callback if you set one up

## Requirements

- Home Assistant 2024.12+ (tested concepts with 2026.x)
- A Grok Bot account
- A Grok Bot **routine** with a **Webhook** trigger
- (Recommended) Home Assistant MCP / Device control connector on the Bot so it can control devices
- Expose the desired entities under **Settings → Voice assistants → Expose**

## Installation

### HACS (recommended)

1. HACS → Integrations → ⋮ → Custom repositories
2. Add `https://github.com/jpc71/ha-grok-bot-assist`
3. Category: **Integration**
4. Download **Grok Bot Assist** and restart Home Assistant

### Manual

Copy `custom_components/grok_bot_assist` into your Home Assistant `config/custom_components/` directory and restart.

## Setup

1. **Settings → Devices & services → Add integration → Grok Bot Assist**
2. Enter:
   - Name (e.g. "My Grok Bot")
   - Webhook URL (from the Grok Bot routine webhook trigger)
   - Authorization header (usually `Bearer <token>` from the same webhook setup)
3. **Settings → Voice assistants** → edit your pipeline (or create one)
4. Set **Conversation agent** to **Grok Bot Assist** (or the name you gave it)
5. (Optional) Keep Prefer handling commands locally enabled if you still want local intents for simple commands

## Grok Bot side

1. Create a routine in Grok Bot
2. Set trigger to **Webhook**
3. Copy the Webhook URL and Authorization header into the HA integration
4. In the routine prompt, instruct the bot to:
   - Understand the incoming `text` as a user query from Home Assistant Assist
   - Use the Home Assistant MCP / Device control tools to inspect and control exposed entities
   - Reply appropriately (the full reply arrives in the Grok Bot app; for HA notifications you can use other integrations or a callback webhook)

Example routine instruction snippet:

```
You are connected to the user's Home Assistant. When you receive a webhook with type "assist_query", treat the "text" field as a spoken request from the user via Assist.
Use your Home Assistant tools (Device control / MCP) to read states and control only the exposed devices as needed.
Keep responses concise for voice follow-up if possible.
```

## Limitations

- Replies from the Bot are **asynchronous**. The Assist pipeline gets an immediate acknowledgment so TTS can speak it. The full answer appears in the Grok Bot app (and any notify/sensor setup you add later).
- No public synchronous chat API for Grok Bots; webhook is the supported external entry point.
- Device control depends on the Bot having a properly configured HA MCP connector and the entities being exposed to Assist.
- Rate limits / usage of your Grok Bot account apply.

## Development / Contributing

This is an early version focused on the Assist conversation agent path. Pull requests welcome for:

- Better reply delivery (notify entity, sensor, persistent notification)
- Conversation continuity improvements
- Optional polling or callback handling for near-real-time responses
- HACS quality improvements

## License

MIT
