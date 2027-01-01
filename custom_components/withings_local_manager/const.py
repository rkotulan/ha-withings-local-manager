"""Integration identifiers."""

DOMAIN = "withings_local_manager"
PANEL = "withings-local-manager"

# Only drivers verified against the corresponding protocol may be registered.
# Keep discovery candidates generic until a proxy reports its driver.
DEFAULT_MODEL = "WBS13"
SCALE_MODELS = {
    DEFAULT_MODEL: {"code": DEFAULT_MODEL, "name": "Body Smart", "tested_firmware": 1311},
}
