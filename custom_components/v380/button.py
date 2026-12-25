"""The four arrows, named as Home Assistant names those of Tapo cameras."""

from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import Head, V380ConfigEntry
from .camera import DOWN, LEFT, RIGHT, UP


@dataclass(frozen=True, kw_only=True)
class Arrow(ButtonEntityDescription):
    """A button and where it sends the head."""

    direction: tuple[int, int]


ARROWS = [
    Arrow(key="pan_left", translation_key="pan_left", direction=LEFT),
    Arrow(key="pan_right", translation_key="pan_right", direction=RIGHT),
    Arrow(key="tilt_up", translation_key="tilt_up", direction=UP),
    Arrow(key="tilt_down", translation_key="tilt_down", direction=DOWN),
]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: V380ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the arrows of one camera."""
    async_add_entities(ArrowButton(entry.runtime_data, arrow) for arrow in ARROWS)


class ArrowButton(ButtonEntity):
    """One arrow: a press is one step."""

    entity_description: Arrow
    _attr_has_entity_name = True

    def __init__(self, head: Head, arrow: Arrow) -> None:
        """Belong to the camera's device."""
        self.entity_description = arrow
        self._head = head
        self._attr_unique_id = f"{head.entry.unique_id}_{arrow.key}"
        self._attr_device_info = head.device

    async def async_press(self) -> None:
        """Turn one step."""
        await self._head.async_step(self.hass, self.entity_description.direction)
