"""Scope an admin request to one linked scale. No implicit secondary fallback."""

from .const import DOMAIN


def selected(hass, msg):
    root = hass.data.get(DOMAIN)
    if "scale" not in msg or not root:
        return root
    second = root.get("second")
    if second and not second.get("retired") and msg["scale"] == second["bridge"].data["scale_identity"]:
        return second
    return None


def instances(runtime):
    if runtime:
        yield runtime
        if runtime.get("second"):
            yield runtime["second"]


def suffix(data):
    return ".second." + data["scale_identity"].replace(":", "") if data.get("secondary") else ""
