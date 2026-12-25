"""Play a V380 camera: its login, its video and its head, on port 8800.

The login answers hold what a real camera answered, with neutral values. Nobody
recorded how a real camera opens its video: that part is what Vyzio's client reads.

On port 8899, the ONVIF serial holds the device number. On port 9999, the bench
reads what the head was asked, switches the camera off, hides its number, changes
its password and counts the logins it refused.
"""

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

# Pan then tilt, as seen on the picture.
ASKED = {
    struct.pack("<I6H", 0xAA, 1000, 1000, pan, tilt, 0, 1): asked
    for asked, (pan, tilt) in {
        "stop": (1000, 1000),
        "left": (1001, 1000),
        "right": (1002, 1000),
        "up": (1000, 1003),
        "down": (1000, 1004),
    }.items()
}

DEVICE_INFORMATION = f"""<?xml version="1.0" encoding="UTF-8"?>
<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://www.w3.org/2003/05/soap-envelope" xmlns:tds="http://www.onvif.org/ver10/device/wsdl">
<SOAP-ENV:Body><tds:GetDeviceInformationResponse><tds:Manufacturer>IPCAM</tds:Manufacturer><tds:Model>IPCAM</tds:Model>
<tds:FirmwareVersion>HS-Camera_No1</tds:FirmwareVersion><tds:SerialNumber>{NUMBER:012x}</tds:SerialNumber>
<tds:HardwareId>00000000-0000-4000-8000-000000000001</tds:HardwareId></tds:GetDeviceInformationResponse>
</SOAP-ENV:Body></SOAP-ENV:Envelope>"""


class Camera:
    """What the camera remembers."""

    def __init__(self) -> None:
        """Start as out of its box."""
        self.password = PASSWORD
        self.hides_its_number = False
        self.refusals = 0
        self.journal: list[dict[str, str | float]] = []
        self._tickets: set[int] = set()

    def log_in(self, frame: bytes) -> bytes:
        """Answer a login: a ticket for its own account, a refusal for any other."""
        number, username, key, secret = struct.unpack_from("<I32x32s16s16s", frame, 13)
        if number != NUMBER:
            return _logged_in(WRONG_NUMBER)
        password = _decrypt(FIRST_KEY, _decrypt(key, secret))
        account = username.rstrip(b"\0"), password.rstrip(b"\0")
        if account != (USERNAME.encode(), self.password.encode()):
            self.refusals += 1
            return _logged_in(REFUSED)
        ticket = secrets.randbits(32) or 1
        self._tickets.add(ticket)
        answer = bytearray(_logged_in(ACCEPTED, ticket))
        struct.pack_into("<32sI", answer, 27, f"{NUMBER}.nvdvr.net".encode(), NUMBER)
        return bytes(answer)

    def opens_video(self, frame: bytes) -> bool:
        """Whether the video is asked with the number and a ticket of the camera."""
        number, ticket = struct.unpack_from("<I6xI", frame, 4)
        return number == NUMBER and ticket in self._tickets

    def hear(self, packet: bytes) -> None:
        """Note what the head is asked, and when."""
        self.journal.append(
            {"asked": ASKED.get(packet, packet.hex()), "at": time.monotonic()}
        )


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
        frame = _read(self.request, 256)
        command = int.from_bytes(frame[:4], "little") if frame else None
        if command == LOG_IN:
            self.request.sendall(camera.log_in(frame))
        elif command == OPEN_VIDEO and camera.opens_video(frame):
            self.request.sendall(struct.pack("<ii24x", VIDEO_OPENED, VIDEO_TOKEN))
            start = _read(self.request, 256)
            if start and struct.unpack_from("<ii", start) == (START_VIDEO, VIDEO_TOKEN):
                self._play()

    def _play(self) -> None:
        while True:
            if not select.select([self.request], [], [], FRAME_SECONDS)[0]:
                self.request.sendall(FRAME)
            elif packet := _read(self.request, 16):
                camera.hear(packet)
            else:
                return


class Onvif(BaseHTTPRequestHandler):
    """The one ONVIF question the bench needs, answered without an account."""

    def do_POST(self) -> None:
        """Give the serial, unless the camera hides it."""
        asked = self.rfile.read(int(self.headers["Content-Length"]))
        if camera.hides_its_number or b"GetDeviceInformation" not in asked:
            return _send(self, 400, "")
        return _send(self, 200, DEVICE_INFORMATION, "application/soap+xml")


class Control(BaseHTTPRequestHandler):
    """The bench's hand on the camera."""

    power: list[socketserver.BaseServer] = []

    def do_GET(self) -> None:
        """Read /journal or /refusals, or act: /new, /off, /hide, /password/<new>."""
        global camera
        match self.path.strip("/").split("/"):
            case ["journal"]:
                return _send(self, 200, json.dumps(camera.journal))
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
