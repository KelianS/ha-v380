"""Turn the head of a V380 camera from Home Assistant."""

import asyncio
from dataclasses import dataclass, field

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo

from .camera import Camera, CameraError, DoesNotAnswer, NotV380, Refused
from .const import CONF_NUMBER, CONF_STEP, DOMAIN

PLATFORMS = [Platform.BUTTON, Platform.NUMBER]
DEFAULT_STEP_MS = 300

type V380ConfigEntry = ConfigEntry[Head]


@dataclass
class Head:
    """The head of one camera: one step at a time."""

    entry: ConfigEntry
    camera: Camera
    _turn: asyncio.Lock = field(default_factory=asyncio.Lock)
    _refused: bool = False

    @property
    def device(self) -> DeviceInfo:
        """The device its arrows belong to."""
        return DeviceInfo(
            identifiers={(DOMAIN, self.entry.unique_id)},
            name=self.entry.title,
            manufacturer="V380",
        )

    @property
    def step_ms(self) -> float:
        """How long one step turns."""
        return self.entry.options.get(CONF_STEP, DEFAULT_STEP_MS)

    async def async_step(self, hass: HomeAssistant, direction: tuple[int, int]) -> None:
        """Turn one step, after the steps asked before it."""
        async with self._turn:
            try:
                # A refused password is not sent again: some cameras lock.
                if self._refused:
                    raise Refused
                await self.camera.async_step(direction, self.step_ms / 1000)
            except Refused as err:
                self._refused = True
                self.entry.async_start_reauth(hass)
                raise _error("password_refused") from err
            except (DoesNotAnswer, NotV380) as err:
                raise _error("does_not_answer") from err
            except CameraError as err:
                raise _error("another_camera") from err


def _error(key: str) -> HomeAssistantError:
    return HomeAssistantError(translation_domain=DOMAIN, translation_key=key)


async def async_setup_entry(hass: HomeAssistant, entry: V380ConfigEntry) -> bool:
    """Set up one camera, without asking it anything."""
    entry.runtime_data = Head(
        entry,
        Camera(
            entry.data[CONF_HOST],
            entry.data[CONF_NUMBER],
            entry.data[CONF_USERNAME],
            entry.data[CONF_PASSWORD],
        ),
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: V380ConfigEntry) -> bool:
    """Remove its arrows: nothing stays open between two presses."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
