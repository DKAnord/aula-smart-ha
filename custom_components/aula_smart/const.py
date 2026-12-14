"""Constants for the Aula Smart (Local) integration."""

from __future__ import annotations

DOMAIN = "aula_smart"
VERSION = "0.6.4"

PLATFORMS = ["sensor", "todo", "calendar", "binary_sensor", "button"]

DEFAULT_ENGINE_URLS = [
    "http://77e7bd71-aula-local-engine:8787",
    "http://ceaba6c4-aula-local-engine:8787",
    "http://local-aula-local-engine:8787",
    "http://aula-local-engine:8787",
    "http://127.0.0.1:8787",
]

CONF_ENGINE_URL = "engine_url"
CONF_CHILDREN = "children"
CONF_CHILD_NAME = "name"
CONF_CHILD_SENSOR = "sensor_entity_id"
CONF_CHILD_CALENDAR = "calendar_entity_id"
CONF_CHILD_INSTITUTION_TYPE = "institution_type"

CONF_EVENING_FLIP_HOUR = "evening_flip_hour"
CONF_SCAN_INTERVAL = "scan_interval_minutes"
CONF_ENABLE_POSTS = "enable_posts_messages"
CONF_ENABLE_ATTACHMENTS = "enable_attachments"
CONF_USE_ONNX_GATE = "use_onnx_gate"
CONF_ENABLED_GEAR_RULES = "enabled_gear_rules"

DEFAULT_EVENING_FLIP_HOUR = 16
DEFAULT_SCAN_INTERVAL = 30
DEFAULT_GEAR_RULES = ["idraet", "svoemning", "udeskole", "bibliotek"]

ALL_GEAR_RULES = {
    "idraet": "Idræt / gymnastik",
    "svoemning": "Svømning / badetøj",
    "udeskole": "Udeskole / udetøj",
    "bibliotek": "Bibliotek / bøger",
}

INSTITUTION_TYPES = {
    "school": "Skole",
    "kindergarten": "Børnehave",
    "nursery": "Vuggestue",
}

CARD_URL_PATH = f"/{DOMAIN}/aula-smart-card.js"
STORAGE_VERSION = 1
MAX_NOTES_STORED = 24
COMPLETED_RETENTION_DAYS = 14
MAX_LESSONS_PER_DAY = 10
MAX_COMMENT_LENGTH = 80
MAX_SENSOR_ATTR_BYTES = 14000
MAX_DISMISSED_IDS = 500
MAX_ACTION_ID_LENGTH = 128
MAX_DRAFT_ITEMS = 25
MAX_MEDIA_FILE_BYTES = 10 * 1024 * 1024
MAX_PARSE_TEXT_CHARS = 50000
MAX_NOTE_TEXT_CHARS = 12000
INST_PROFILE_IDS_KEY = f"{DOMAIN}_inst_profile_ids"
