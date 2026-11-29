# Grok Bot Assist for Home Assistant

Custom Home Assistant integration that adds a **conversation agent** for Assist pipelines, forwarding voice/text queries to your **Grok Bot** via a routine webhook.

Your Grok Bot (with Home Assistant MCP / Device control connector) can then reason, answer, and control the devices you have exposed to Assist. The bot speaks the real answer later on the satellite that asked, with `assist_satellite.announce`. This integration only has to finish the pipeline quickly.

## Why this exists

Grok Bots are long-lived agents with memory, tools, and connectors (including Home Assistant MCP for device control). Home Assistant Assist pipelines expect a synchronous conversation agent that returns text for TTS. This integration bridges the two:

1. Assist (STT) → this conversation agent
2. Agent POSTs the query to your Grok Bot routine webhook in the background
3. Agent returns immediately, using the acknowledgment you configured, so the voice pipeline can finish
4. Grok Bot processes asynchronously and announces the real answer on the originating satellite

## Requirements

- Home Assistant 2024.12+ (acknowledgment tone behavior checked against current 2026.x)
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

Existing config entries keep working after an update. When the new options are missing, the acknowledgment is the short spoken default ("Okay.").

## Options

Open the integration and choose **Configure**. Options apply to the next request. You do not re-add the integration, and you do not restart Home Assistant.

| Acknowledgment | What you hear |
| --- | --- |
| Short spoken acknowledgment (default) | The satellite speaks the text in **Spoken acknowledgment**. The default is `Okay.` You can change that text. |
| Tone only | No words. After the pipeline finishes, the satellite plays Home Assistant's built-in Assist chime (`/api/assist_satellite/static/preannounce.mp3`) through `assist_satellite.announce`. |
| Silent | Nothing. The pipeline ends with an empty speech response. |

The webhook call is not awaited. A slow or failing webhook cannot hold the satellite in "processing". HTTP errors are written to the Home Assistant log with the status code and a short response body. They are not spoken.

### Why tone works this way

A conversation agent can only return speech. On current Home Assistant (2026.x) the Assist pipeline skips text-to-speech when that speech is empty or whitespace, then sends run-end. ESPHome / Home Assistant Voice Preview Edition treats run-end with no TTS as "nevermind" and returns to the wake word, so the device is not left waiting.

The pipeline's own acknowledge beep is not available to a custom agent. Core plays `acknowledge.mp3` only for the built-in Home Assistant agent, and only when a local intent's targets are all in the satellite's area.

Tone mode therefore returns empty speech, waits until the satellite entity is `idle` (so `announce` does not cancel the pipeline that is still running), then plays the preannounce chime as the announcement media with `preannounce: false`. That is one chime, not a chime plus speech. Typed Assist has no satellite, so tone mode is silent there. The text dialog shows an empty reply.

## Grok Bot side

1. Create a routine in Grok Bot
2. Set trigger to **Webhook**
3. Copy the Webhook URL and Authorization header into the HA integration
4. In the routine prompt, instruct the bot to:
   - Understand the incoming `text` as a user query from Home Assistant Assist
   - Use the Home Assistant MCP / Device control tools to inspect and control exposed entities
   - Speak the answer on the originating satellite with `assist_satellite.announce`, targeting `satellite_id`

Webhook payload:

| Field | Meaning |
| --- | --- |
| `type` | Always `assist_query` |
| `source` | Always `home_assistant` |
| `text` | What the user said |
| `conversation_id` | Assist conversation id |
| `language` | Pipeline language |
| `device_id` | Originating device, when Assist provides one |
| `satellite_id` | `assist_satellite` entity. If Assist sends only `device_id`, the integration fills this from that device's satellite entity |
| `agent_id` | This conversation entity id, for example `conversation.grok_bot` |
| `area` | Area name of the originating device, or `null` when it has none |
| `extra_system_prompt` | Pipeline extra prompt, when set |

Example routine instruction snippet:

```
You are connected to the user's Home Assistant. When you receive a webhook with type "assist_query" and source "home_assistant", treat "text" as a spoken request from Assist.
Use your Home Assistant tools (Device control / MCP) to read states and control only the exposed devices as needed.
When you have the answer, call assist_satellite.announce on "satellite_id" with a short spoken message. Use "area" when the request depends on where the user is.
Do not repeat the acknowledgment Home Assistant already played.
```

## Limitations

- The Assist pipeline does not wait for the bot. It plays the configured acknowledgment (or nothing) and returns the satellite to idle. The answer arrives later as an announcement.
- Tone mode needs an `assist_satellite` entity that supports announce (Home Assistant Voice Preview Edition and other ESPHome voice satellites). The typed Assist dialog has no speaker for the chime, so it stays silent.
- If the satellite is still busy when the chime would play, the chime is skipped and a warning is logged. That avoids cancelling a pipeline that is still running.
- No public synchronous chat API for Grok Bots; webhook is the supported external entry point.
- Device control depends on the Bot having a properly configured HA MCP connector and the entities being exposed to Assist.
- Rate limits / usage of your Grok Bot account apply.

## Development / Contributing

This integration is the Assist conversation agent plus the options above. Pull requests welcome for:

- Conversation continuity improvements
- Optional callback handling for near-real-time responses
- HACS quality improvements

## License

MIT
