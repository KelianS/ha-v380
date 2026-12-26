"""How long one step turns, for the owner to tune on the real camera."""

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import Head, V380ConfigEntry
from .const import CONF_STEP


async def async_setup_entry(
    hass: HomeAssistant,
    entry: V380ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the step of one camera."""
    async_add_entities([Step(entry.runtime_data)])


class Step(NumberEntity):
    """The time between "turn" and "stop", kept with the camera."""

    _attr_has_entity_name = True
    _attr_translation_key = "step"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _attr_native_unit_of_measurement = UnitOfTime.MILLISECONDS
    _attr_native_min_value = 50
    _attr_native_max_value = 2000
    _attr_native_step = 50

    def __init__(self, head: Head) -> None:
        """Belong to the camera's device."""
        self._head = head
        self._attr_unique_id = f"{head.entry.unique_id}_step"
        self._attr_device_info = head.device

    @property
    def native_value(self) -> float:
        """Read it where Home Assistant keeps the camera."""
        return self._head.step_ms

    async def async_set_native_value(self, value: float) -> None:
        """Keep it with the camera, so that it outlives a restart."""
        self.hass.config_entries.async_update_entry(
            self._head.entry, options={CONF_STEP: value}
        )
        self.async_write_ha_state()
