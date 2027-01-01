"""Build an ESPHome package for a proxy that already owns its API and radio."""

import re


def proxy_package(node_yaml: str) -> str:
    """Keep the original ESPHome tags and C++ in the generated node YAML."""
    blocks = {}
    for block in re.split(r"(?=^[a-z][a-z0-9_]*:)", node_yaml, flags=re.M):
        if block:
            blocks[block.split(":", 1)[0]] = block
    # Keep the action on the existing encrypted API. Never ship a second API key.
    actions, marker, _ = blocks["api"].partition("\n  encryption:\n")
    if not marker or "  learn_members: true\n" not in blocks["body_smart"]:
        raise ValueError("Expected the first-reading template with an encrypted API")
    return "\n".join(
        [
            "# Include under packages in an existing ESP-IDF Bluetooth proxy.",
            "# Keep the node's encrypted API, Wi-Fi, OTA and BLE tracker.",
            blocks["external_components"].rstrip(),
            blocks["time"].rstrip(),
            "esp32_ble:\n  io_capability: keyboard_display\n  max_connections: 4",
            blocks["ble_client"].rstrip(),
            blocks["withings_manager"].rstrip(),
            actions,
            blocks["body_smart"].rstrip(),
            "",
        ]
    )
