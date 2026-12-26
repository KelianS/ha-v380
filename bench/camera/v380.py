"""Play a V380 camera: its login, its video and its head, on port 8800.

On port 8899, its ONVIF serial holds its number.
"""

from contextlib import suppress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import secrets
import select
import socket
import socketserver
import struct
import threading
import time

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

PORT, ONVIF_PORT, CONTROL_PORT = 8800, 8899, 9999
NUMBER = 12345678
USERNAME = "fixture-user"
PASSWORD = "fixture-pass"

LOG_IN, LOGGED_IN = 1167, 1168
ACCEPTED, REFUSED, WRONG_NUMBER = 1001, 1012, 1018
OPEN_VIDEO, VIDEO_OPENED, START_VIDEO = 301, 401, 303
VIDEO_TOKEN = 402
FIRST_KEY = b"macrovideo+*#!^@"

# A piece of video: 500 bytes, the only piece of its picture.
FRAME = struct.pack("<BBxHHH3x", 0x7F, 1, 1, 0, 500) + bytes(500)
FRAME_SECONDS = 0.05
# The head obeys only who was sent this much video.
FRAMES_BEFORE = 5

# The packets of Vyzio's client, byte for byte: pan then tilt, as seen on the picture.
ASKED = {
    bytes.fromhex(f"aa000000e803e803{turn}00000100"): asked
    for asked, turn in {
        "stop": "e803e803",
        "left": "e903e803",
        "right": "ea03e803",
        "up": "e803eb03",
        "down": "e803ec03",
    }.items()
}

# Nobody measured what ends a move of the real head. The three heads it may be,
# and what stops each: the last one turns a moment for each packet, then stops alone.
HEADS = {
    "turns until it is told to stop": "stop",
    "turns until the line closes": "closed",
    "turns a moment for each packet": None,
}
MOMENT_SECONDS = 0.1

DEVICE_INFORMATION = """<?xml version="1.0" encoding="UTF-8"?>
<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://www.w3.org/2003/05/soap-envelope" xmlns:tds="http://www.onvif.org/ver10/device/wsdl">
<SOAP-ENV:Body><tds:GetDeviceInformationResponse><tds:Manufacturer>IPCAM</tds:Manufacturer><tds:Model>IPCAM</tds:Model>
<tds:FirmwareVersion>HS-Camera_No1</tds:FirmwareVersion><tds:SerialNumber>{number:012x}</tds:SerialNumber>
<tds:HardwareId>00000000-0000-4000-8000-000000000001</tds:HardwareId></tds:GetDeviceInformationResponse>
</SOAP-ENV:Body></SOAP-ENV:Envelope>"""


class Camera:
    """What the camera remembers."""

    def __init__(self) -> None:
        """Start as out of its box."""
        self.number = NUMBER
        self.password = PASSWORD
        self.hides_its_number = False
        self.refusals = 0
        self.heard: list[tuple[str, float]] = []
        self._tickets: set[int] = set()

    def log_in(self, frame: bytes) -> bytes:
        """Answer a login: a ticket for its own account, a refusal for any other."""
        *start, number, username, key, secret = struct.unpack_from(
            "<IBII32x32s16s16s", frame, 4
        )
        if number != self.number:
            return _logged_in(WRONG_NUMBER)
        if start != [1022, 2, 1]:
            # No recorded login starts otherwise: what a camera answers is not known.
            return b""
        password = _decrypt(FIRST_KEY, _decrypt(key, secret))
        account = username.rstrip(b"\0"), password.rstrip(b"\0")
        if account != (USERNAME.encode(), self.password.encode()):
            self.refusals += 1
            return _logged_in(REFUSED)
        ticket = secrets.randbits(32) or 1
        self._tickets.add(ticket)
        return _logged_in(ACCEPTED, ticket)

    def opens_video(self, frame: bytes) -> bool:
        """Whether the video is asked as Vyzio's client asks it, with a ticket."""
        number, rate, ticket, *end = struct.unpack_from("<I4xHI4xII", frame, 4)
        asked = [number, rate, *end]
        return ticket in self._tickets and asked == [self.number, 20, 4097, 1]

    def hear(self, asked: str) -> None:
        """Note what the head is asked, or that its line closed, and when."""
        self.heard.append((asked, time.monotonic()))


def moves(heard: list[tuple[str, float]], stops: str | None) -> list[dict]:
    """Return where a head turned and for how long, None when it still turns."""
    turned: list[list] = []
    for asked, at in heard:
        turning = turned and (turned[-1][2] is None or turned[-1][2] > at)
        if asked in ("stop", "closed"):
            if turning and asked == stops:
                turned[-1][2] = at
        elif turning and asked == turned[-1][0]:
            if not stops:
                turned[-1][2] = at + MOMENT_SECONDS
        else:
            if turning:
                turned[-1][2] = at
            turned.append([asked, at, None if stops else at + MOMENT_SECONDS])
    return [
        {"turned": way, "seconds": until and until - since}
        for way, since, until in turned
    ]


def _logged_in(verdict: int, ticket: int = 0) -> bytes:
    return struct.pack("<ii4xBI239x", LOGGED_IN, verdict, 3, ticket)


def _decrypt(key: bytes, block: bytes) -> bytes:
    return Cipher(algorithms.AES(key), modes.ECB()).decryptor().update(block)


def _read(line: socket.socket, size: int) -> bytes | None:
    """Read a whole message, or nothing when the other end hung up."""
    message = b""
    while len(message) < size:
        if not (piece := line.recv(size - len(message))):
            return None
        message += piece
    return message


class Line(socketserver.BaseRequestHandler):
    """One connection to port 8800: a login, or the video with the head."""

    def handle(self) -> None:
        """Answer the first message, then play the video if it asked for it."""
        watched = camera
        frame = _read(self.request, 256)
        command = int.from_bytes(frame[:4], "little") if frame else None
        if command == LOG_IN:
            self.request.sendall(watched.log_in(frame))
        elif command == OPEN_VIDEO and watched.opens_video(frame):
            self.request.sendall(struct.pack("<ii24x", VIDEO_OPENED, VIDEO_TOKEN))
            start = _read(self.request, 256)
            if start and struct.unpack_from("<ii", start) == (START_VIDEO, VIDEO_TOKEN):
                with suppress(OSError):
                    self._play(watched)
                watched.hear("closed")

    def _play(self, watched: Camera) -> None:
        sent, next_frame = 0, time.monotonic()
        while True:
            wait = max(0, next_frame - time.monotonic())
            if not select.select([self.request], [], [], wait)[0]:
                self.request.sendall(FRAME)
                sent, next_frame = sent + 1, next_frame + FRAME_SECONDS
            elif not (packet := _read(self.request, 16)):
                return
            elif sent < FRAMES_BEFORE:
                watched.hear("before the video")
            else:
                watched.hear(ASKED.get(packet, packet.hex()))


class Onvif(BaseHTTPRequestHandler):
    """The one ONVIF question the bench needs, answered without an account."""

    def do_POST(self) -> None:
        """Give the serial, unless the camera hides it."""
        asked = self.rfile.read(int(self.headers["Content-Length"]))
        if camera.hides_its_number or b"GetDeviceInformation" not in asked:
            return _send(self, 400, "")
        serial = DEVICE_INFORMATION.format(number=camera.number)
        return _send(self, 200, serial, "application/soap+xml")


class Control(BaseHTTPRequestHandler):
    """The bench's hand on the camera."""

    power: list[socketserver.BaseServer] = []

    def do_GET(self) -> None:
        """Tell what happened to the camera, or change it."""
        global camera
        match self.path.strip("/").split("/"):
            case ["head"]:
                heads = {
                    head: moves(camera.heard, stops) for head, stops in HEADS.items()
                }
                return _send(self, 200, json.dumps(heads))
            case ["refusals"]:
                return _send(self, 200, str(camera.refusals))
            case ["new"]:
                camera = Camera()
                switch(on=True)
            case ["off"]:
                switch(on=False)
            case ["hide"]:
                camera.hides_its_number = True
            case ["password", new]:
                camera.password = new
            case ["number", new]:
                camera.number = int(new)
            case _:
                return _send(self, 404, "")
        return _send(self, 200, "")


class Server(socketserver.ThreadingTCPServer):
    """Port 8800, free again as soon as the camera is switched off."""

    allow_reuse_address = True
    daemon_threads = True


def switch(on: bool) -> None:
    """Switch the camera off, or on: off, nothing listens on its ports."""
    for server in Control.power:
        server.shutdown()
        server.server_close()
    Control.power = (
        [Server(("", PORT), Line), ThreadingHTTPServer(("", ONVIF_PORT), Onvif)]
        if on
        else []
    )
    for server in Control.power:
        threading.Thread(target=server.serve_forever, daemon=True).start()


def _send(
    handler: BaseHTTPRequestHandler, status: int, body: str, kind: str = "text/plain"
) -> None:
    content = body.encode()
    handler.send_response(status)
    handler.send_header("Content-Type", kind)
    handler.send_header("Content-Length", str(len(content)))
    handler.end_headers()
    handler.wfile.write(content)


if __name__ == "__main__":
    camera = Camera()
    switch(on=True)
    ThreadingHTTPServer(("", CONTROL_PORT), Control).serve_forever()
