"""Speak to a V380 camera on its own port, to turn its head.

The protocol as Vyzio's client speaks it, itself read from prsyahmi/v380.
"""

import asyncio
from contextlib import suppress
from dataclasses import dataclass, field
import re
import secrets
import string
import struct

import aiohttp
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from yarl import URL

PORT = 8800
ONVIF_PORT = 8899
ANSWER_SECONDS = 5

LOG_IN, LOGGED_IN = 1167, 1168
ACCEPTED, WRONG_NUMBER = 1001, 1018
OPEN_VIDEO, START_VIDEO = 301, 303
VIDEO = 0x7F
# The camera obeys only who is watching its video.
FRAMES_BEFORE = 5
# One packet may turn the head for a moment only: prsyahmi/v380 holds a move by
# sending it again with each picture, 20 a second.
SECONDS_BETWEEN = 0.05
# The time the camera needs to take a packet in before the line closes.
SECONDS_AFTER = 0.2

FIRST_KEY = b"macrovideo+*#!^@"
KEY_LETTERS = string.ascii_letters + string.digits + "!@#$%^&*()_+-="

# Pan then tilt, 1000 for neither. Left and right are as seen on the picture:
# Vyzio found them by turning a real camera, the other way round in prsyahmi/v380.
STOP = (1000, 1000)
LEFT, RIGHT, UP, DOWN = (1001, 1000), (1002, 1000), (1000, 1003), (1000, 1004)

ASK_THE_SERIAL = (
    '<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"><s:Body>'
    '<GetDeviceInformation xmlns="http://www.onvif.org/ver10/device/wsdl"/>'
    "</s:Body></s:Envelope>"
)
SERIAL = re.compile(r"SerialNumber>[0-9a-f]{4}([0-9a-f]{8})<", re.IGNORECASE)


class CameraError(Exception):
    """The camera did not do what was asked."""


class DoesNotAnswer(CameraError):
    """Nothing answers at this address, or it stopped."""


class NotV380(CameraError):
    """What is at this address is not a V380 camera."""


class WrongNumber(CameraError):
    """The camera does not know this device number."""


class Refused(CameraError):
    """The camera refused the user name or the password."""


async def async_find_number(hass: HomeAssistant, host: str) -> int | None:
    """Read the device number in the camera's ONVIF serial, asked without an account."""
    try:
        async with async_get_clientsession(hass).post(
            URL.build(
                scheme="http", host=host, port=ONVIF_PORT, path="/onvif/device_service"
            ),
            data=ASK_THE_SERIAL,
            headers={"Content-Type": "application/soap+xml; charset=utf-8"},
            timeout=aiohttp.ClientTimeout(total=ANSWER_SECONDS),
        ) as answer:
            serial = SERIAL.search(await answer.text(errors="replace"))
    except aiohttp.ClientError, TimeoutError, ValueError:
        return None
    return int(serial[1], 16) or None if serial else None


async def async_recognise(host: str) -> None:
    """Make sure a V380 camera is there: it answers a login that carries no account."""
    await _async_ask(host, _frame(LOG_IN))


@dataclass(frozen=True)
class Camera:
    """A camera and its account."""

    host: str
    number: int = field(repr=False)
    username: str
    password: str = field(repr=False)

    async def async_log_in(self) -> int:
        """Return the ticket the camera gives to its account."""
        frame = _frame(LOG_IN)
        struct.pack_into("<IBII", frame, 4, 1022, 2, 1, self.number)
        key = "".join(secrets.choice(KEY_LETTERS) for _ in range(16)).encode()
        password = struct.pack("16s", self.password.encode())
        struct.pack_into(
            "32s16s16s",
            frame,
            49,
            self.username.encode(),
            key,
            _encrypt(key, _encrypt(FIRST_KEY, password)),
        )
        verdict, ticket = await _async_ask(self.host, frame)
        if verdict == WRONG_NUMBER:
            raise WrongNumber
        if verdict != ACCEPTED or not ticket:
            raise Refused
        return ticket

    async def async_step(self, direction: tuple[int, int], seconds: float) -> None:
        """Turn the head one way for a while, then stop it."""
        ticket = await self.async_log_in()
        try:
            async with asyncio.timeout(ANSWER_SECONDS):
                reader, writer = await asyncio.open_connection(self.host, PORT)
        except (OSError, TimeoutError) as err:
            raise DoesNotAnswer from err
        try:
            async with asyncio.timeout(ANSWER_SECONDS):
                await self._async_watch_video(reader, writer, ticket)
            try:
                with suppress(TimeoutError):
                    async with asyncio.timeout(seconds):
                        while not reader.at_eof():
                            writer.write(_head_packet(direction))
                            await _async_keep_watching(reader, SECONDS_BETWEEN)
            finally:
                # Whatever happens, a head that was sent off is told to stop.
                writer.write(_head_packet(STOP))
                await writer.drain()
            if reader.at_eof():
                raise DoesNotAnswer
            await _async_keep_watching(reader, SECONDS_AFTER)
        except (OSError, TimeoutError, asyncio.IncompleteReadError) as err:
            raise DoesNotAnswer from err
        finally:
            writer.close()

    async def _async_watch_video(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        ticket: int,
    ) -> None:
        opening = _frame(OPEN_VIDEO)
        struct.pack_into("<I4xHI4xII", opening, 4, self.number, 20, ticket, 4097, 1)
        writer.write(opening)
        opened = await reader.readexactly(32)
        start = _frame(START_VIDEO)
        start[4:8] = opened[4:8]
        writer.write(start)
        frames = 0
        while frames < FRAMES_BEFORE:
            header = await reader.readexactly(12)
            if header[0] == VIDEO:
                await reader.readexactly(int.from_bytes(header[7:9], "little"))
                frames += 1


def _frame(command: int) -> bytearray:
    frame = bytearray(256)
    struct.pack_into("<i", frame, 0, command)
    return frame


def _head_packet(direction: tuple[int, int]) -> bytes:
    return struct.pack("<I6H", 0xAA, 1000, 1000, *direction, 0, 1)


def _encrypt(key: bytes, block: bytes) -> bytes:
    return Cipher(algorithms.AES(key), modes.ECB()).encryptor().update(block)


async def _async_ask(host: str, frame: bytes) -> tuple[int, int]:
    """Send a login, and return the camera's verdict and its ticket."""
    try:
        async with asyncio.timeout(ANSWER_SECONDS):
            reader, writer = await asyncio.open_connection(host, PORT)
            try:
                writer.write(frame)
                answer = await reader.readexactly(256)
            finally:
                writer.close()
    except (ConnectionRefusedError, asyncio.IncompleteReadError) as err:
        raise NotV380 from err
    except (OSError, TimeoutError, ValueError) as err:
        raise DoesNotAnswer from err
    command, verdict, ticket = struct.unpack_from("<ii5xI", answer)
    if command != LOGGED_IN:
        raise NotV380
    return verdict, ticket


async def _async_keep_watching(reader: asyncio.StreamReader, seconds: float) -> None:
    with suppress(TimeoutError):
        async with asyncio.timeout(seconds):
            while await reader.read(65536):
                pass
