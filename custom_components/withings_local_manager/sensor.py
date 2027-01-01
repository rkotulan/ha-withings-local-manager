"""HA-native entities for confirmed members without an existing weight binding."""

from datetime import UTC, datetime

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.core import callback

from .const import DOMAIN
from .detection import active_profiles
from .records import METRICS, projected
from .scales import instances, suffix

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
    for runtime in instances(hass.data[DOMAIN]):
        _register(runtime["history"], hass, entry, async_add_entities)
    if people := hass.data[DOMAIN].get("people"):
        _shared(people, hass, entry, async_add_entities)


def _shared(people, hass, entry, async_add_entities):
    """Keep local entity IDs and Recorder histories untouched, including on unlink."""
    registered = {}

    @callback
    def update():
        pending, active = [], set()
        for pid, person in people.linked().items():
            latest = people.latest(person)
            details = any(
                len(p["screens"]) > 1
                for r, member in zip(people.targets, person["profiles"], strict=True)
                for p in r["bridge"].data["base"]["profiles"] if p["id"] == member
            )
            for key in FIELDS:
                if key not in ("weight", "measured_at") and not details:
                    continue
                pair = pid, key
                active.add(pair)
                if pair not in registered:
                    registered[pair] = MemberSensor(people, pid, key, hass.config.language, shared=True)
                    pending.append(registered[pair])
                value = None
                if latest:
                    at, origin, values, *_ = latest
                    value = datetime.fromtimestamp(at, UTC) if key == "measured_at" else (
                        values[METRICS.index(KEYS.get(key, key))]
                    )
                registered[pair].refresh(person["fields"]["name"], value,
                                         latest[1] if latest else None)
        for pair in registered.keys() - active:
            registered[pair].refresh(None, None)
        if pending:
            async_add_entities(pending)

    people.listeners.add(update)
    entry.async_on_unload(lambda: people.listeners.discard(update))
    update()


def _register(history, hass, entry, async_add_entities):
    registered = {}

    @callback
    def update():
        pending = []
        current = set()
        for profile in active_profiles(history):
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

    def __init__(self, history, pid, key, language, *, shared=False):
        self.history, self.pid, self.key = history, pid, key
        scope = ".person" if shared else suffix(history.bridge.data)
        self._attr_unique_id = f"{scope[1:]}_{pid}_{key}" if scope else f"{pid}_{key}"
        self.scale_label = (" · " + scope[-4:]) if scope else ""
        if shared:
            self.scale_label = " · Společné" if language == "cs" else " · Combined"
        self.label = FIELDS[key][0 if language == "cs" else 1]
        self._attr_native_unit_of_measurement = FIELDS[key][2]
        self.attached = False
        if key == "measured_at":
            self._attr_device_class = SensorDeviceClass.TIMESTAMP
        elif self._attr_native_unit_of_measurement == "kg":
            self._attr_suggested_display_precision = 2
            self._attr_device_class = SensorDeviceClass.WEIGHT
        # Preserve the recorder contract of a transferred ESPHome sensor.
        original = None if shared else history.bridge.data.get("sensor_metadata", {}).get(self.unique_id)
        self.local_clock = False
        if original:
            self._attr_native_unit_of_measurement = original["unit"]
            self._attr_device_class = (
                SensorDeviceClass(original["class"]) if original["class"] else None
            )
            if original["measurement"]:
                self._attr_state_class = SensorStateClass.MEASUREMENT
            self.local_clock = key == "measured_at" and not original["class"]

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

    def refresh(self, name, value, origin=None):
        self._attr_available = name is not None
        self._attr_extra_state_attributes = {"scale_number": origin} if origin else None
        if name:
            self._attr_name = f"Withings {name} · {self.label}{self.scale_label}"
        if self.local_clock and value is not None:
            value = value.astimezone(self.history.zone).strftime("%Y-%m-%d %H:%M:%S")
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
