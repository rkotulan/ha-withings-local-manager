"""HA-native entities for confirmed members without an existing weight binding."""

from datetime import UTC, datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import callback

from .const import DOMAIN
from .records import METRICS, projected

FIELDS = {
    "weight": ("Hmotnost", "Weight", "kg"),
    "measured_at": ("Čas měření", "Measured at", None),
    "fat": ("Tuk", "Fat mass", "kg"),
    "muscle": ("Svaly", "Muscle mass", "kg"),
    "water": ("Voda", "Water", "kg"),
    "bone": ("Kosti", "Bone mass", "kg"),
    "heart_rate": ("Tep", "Heart rate", "bpm"),
    "visceral_fat": ("Viscerální tuk", "Visceral fat", None),
    "bmr": ("BMR", "BMR", "kcal/day"),
    "metabolic_age": ("Metabolický věk", "Metabolic age", "y"),
}
KEYS = {"fat": "fat_mass", "muscle": "muscle_mass", "bone": "bone_mass"}


async def async_setup_entry(hass, entry, async_add_entities):
    history = hass.data[DOMAIN]["history"]
    registered = {}

    @callback
    def update():
        pending = []
        current = set()
        for profile in history.bridge.data["base"]["profiles"]:
            pid = profile["id"]
            if pid in history.legacy.values():
                continue
            rows, blocked = projected(history.data, pid)
            at = max((int(k) for k in rows if int(k) not in blocked), default=None)
            for key in FIELDS:
                if len(profile["screens"]) == 1 and key not in (
                    "weight",
                    "measured_at",
                ):
                    continue
                pair = (pid, key)
                current.add(pair)
                if pair not in registered:
                    registered[pair] = MemberSensor(
                        history, pid, key, hass.config.language
                    )
                    pending.append(registered[pair])
                value = None
                if at is not None:
                    value = (
                        datetime.fromtimestamp(at, UTC)
                        if key == "measured_at"
                        else rows[str(at)][METRICS.index(KEYS.get(key, key))]
                    )
                registered[pair].refresh(profile["name"], value)
        for pair in registered.keys() - current:
            registered[pair].refresh(None, None)
        if pending:
            async_add_entities(pending)

    history.listeners.add(update)
    entry.async_on_unload(lambda: history.listeners.discard(update))
    update()


class MemberSensor(SensorEntity):
    _attr_should_poll = False

    def __init__(self, history, pid, key, language):
        self.history, self.pid, self.key = history, pid, key
        self._attr_unique_id = f"{pid}_{key}"
        self.label = FIELDS[key][0 if language == "cs" else 1]
        self._attr_native_unit_of_measurement = FIELDS[key][2]
        self.attached = False
        if key == "measured_at":
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        elif self._attr_native_unit_of_measurement == "kg":
            self._attr_suggested_display_precision = 2
            self._attr_device_class = SensorDeviceClass.WEIGHT

    def bind(self):
        fields = self.history.sensors.setdefault(self.pid, {})
        if self.attached and self._attr_available:
            fields[self.key] = self.entity_id
            if self.key == "weight":
                self.history.entities[self.entity_id] = self.pid
        else:
            if fields.get(self.key) == self.entity_id:
                fields.pop(self.key)
            self.history.entities.pop(self.entity_id, None)

    def refresh(self, name, value):
        self._attr_available = name is not None
        if name:
            self._attr_name = f"Withings {name} · {self.label}"
        self._attr_native_value = value
        if self.attached:
            self.bind()
            self.async_write_ha_state()

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        self.attached = True
        self.bind()

    async def async_will_remove_from_hass(self):
        self.attached = False
        self.bind()
        await super().async_will_remove_from_hass()
