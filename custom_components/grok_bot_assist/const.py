"""Constants for Grok Bot Assist."""

DOMAIN = "grok_bot_assist"
CONF_WEBHOOK_URL = "webhook_url"
CONF_AUTH_HEADER = "auth_header"
CONF_NAME = "name"
DEFAULT_NAME = "Grok Bot"
REQUEST_TIMEOUT = 30

CONF_ACK_MODE = "ack_mode"
CONF_ACK_TEXT = "ack_text"

ACK_MODE_SPOKEN = "spoken"
ACK_MODE_TONE = "tone"
ACK_MODE_SILENT = "silent"
ACK_MODES = (ACK_MODE_SPOKEN, ACK_MODE_TONE, ACK_MODE_SILENT)
DEFAULT_ACK_MODE = ACK_MODE_SPOKEN
DEFAULT_ACK_TEXT = "Okay."

# assist_satellite.announce cancels a pipeline that is still running, and the
# satellite needs a moment after RUN_END to leave its awaiting-response state.
ACK_TONE_IDLE_TIMEOUT = 5.0
ACK_TONE_SETTLE_SECONDS = 0.4

# Public state value of assist_satellite.AssistSatelliteState.IDLE.
SATELLITE_STATE_IDLE = "idle"

# Built-in Assist chime. Matches assist_satellite.const.PREANNOUNCE_URL.
# Played as the announcement media with preannounce disabled, so it sounds once.
ACK_TONE_MEDIA_ID = "/api/assist_satellite/static/preannounce.mp3"
ASSIST_SATELLITE_DOMAIN = "assist_satellite"
ASSIST_SATELLITE_ANNOUNCE_SERVICE = "announce"
