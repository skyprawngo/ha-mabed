"""Local Blynk Legacy endpoint for one Ma Bed 2M+."""
import asyncio
import hmac
import struct
import time

HEADER = struct.Struct("!BHH")
LIMITS = {11: 80, 13: 45, 14: 850, 52: 1, 61: 1}


async def read_frame(reader):
    kind, mid, size = HEADER.unpack(await reader.readexactly(5))
    if not kind:
        return kind, mid, b""
    if size > 2048:
        raise ValueError("Oversized frame")
    return kind, mid, await reader.readexactly(size)


class BedServer:
    def __init__(self, token):
        self._token = token.encode()
        self._server = self._active = None
        self._clients = set()
        self._mid = 0
        self.listeners = set()
        self.values = {}

    @property
    def connected(self):
        return self._active is not None and not self._active.is_closing()

    async def start(self, port, host="0.0.0.0"):
        self._server = await asyncio.start_server(self._handle, host, port)
        return self._server.sockets[0].getsockname()[1]

    async def close(self):
        server, self._server = self._server, None
        server.close()
        for writer in self._clients:
            writer.close()
        self._activate(None)
        await server.wait_closed()

    def _activate(self, writer):
        if self._active:
            self._active.close()
        self._active = writer
        self.values.clear()
        self._notify()

    def _notify(self):
        for callback in tuple(self.listeners):
            callback()

    def _send(self, kind, body):
        if not self.connected:
            raise ConnectionError("Bed offline")
        self._mid = self._mid % 65535 + 1
        self._active.write(HEADER.pack(kind, self._mid, len(body)) + body)

    async def stop_motion(self):
        self._send(20, b"vw\x0041\x001")
        await asyncio.wait_for(self._active.drain(), 2)

    def _update(self, body):
        parts = body.split(b"\0")
        if len(parts) < 3 or parts[0] not in (b"vw", b"pw"):
            return
        if not parts[1].isdigit() or not parts[2].isdigit():
            return
        pin, value = map(int, parts[1:3])
        if value <= LIMITS.get(pin, -1) and self.values.get(pin) != value:
            self.values[pin] = value
            self._notify()

    async def _handle(self, reader, writer):
        if self._server is None or len(self._clients) >= 8:
            writer.close()
            return
        self._clients.add(writer)
        try:
            kind, mid, body = await asyncio.wait_for(read_frame(reader), 5)
            if self._server is None or kind != 29 or not hmac.compare_digest(body, self._token):
                return
            self._activate(writer)
            writer.write(HEADER.pack(0, mid, 200))
            while self._active is writer:
                kind, mid, body = await asyncio.wait_for(read_frame(reader), 35)
                if self._active is not writer or kind == 29:
                    break
                if not kind:
                    continue
                writer.write(HEADER.pack(0, mid, 200))
                if kind == 17 and body.split(b"\0")[0] == b"rtc":
                    self._send(17, b"rtc\0" + str(int(time.time())).encode())
                elif kind == 20:
                    self._update(body)
                await asyncio.wait_for(writer.drain(), 5)
        except (OSError, asyncio.IncompleteReadError, ValueError):
            pass
        finally:
            self._clients.discard(writer)
            writer.close()
            if self._active is writer:
                self._activate(None)
