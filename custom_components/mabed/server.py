"""Local Blynk Legacy endpoint for one Ma Bed 2M+."""
import asyncio
from collections import deque
from datetime import datetime, timezone
import hmac
import re
import struct
import time

NUMBER = re.compile(rb"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)")
PIN_OPS = {b"vw", b"pw", b"aw", b"dw", b"vr", b"pr", b"ar", b"dr"}
HEADER = struct.Struct("!BHH")
POSITIONS = (11, 13, 14)
REFRESH_DELAYS = (0.2, 1.0, 2.5)
PIN_GAP = 0.25
REPLY_TIMEOUT = 2
READ_DELAYS = (1, 2, 4, 8, 15)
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
        self._reads = {}
        self.listeners = set()
        self.values = {}
        self.targets = {}
        self.quality = {}
        self.trace = deque(maxlen=300)
        self.trace_listeners = set()
        self.last_rx = None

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
        for timer in self._reads.values():
            timer.cancel()
        self._reads.clear()
        self._active = writer
        if writer:
            self._schedule_reads()
        self.last_rx = None
        self.values.clear()
        self.targets.clear()
        self.quality.clear()
        self._notify()

    def _notify(self):
        for callback in tuple(self.listeners):
            callback()

    def _send(self, kind, body):
        if not self.connected:
            raise ConnectionError("Bed offline")
        self._mid = self._mid % 65535 + 1
        self._active.write(HEADER.pack(kind, self._mid, len(body)) + body)

        if kind == 20:
            self._trace_pin("TX", self._mid, body)

    def _trace_pin(self, direction, mid, body):
        # Never store arbitrary text, authentication frames or raw payloads.
        fields = body.split(b"\0")
        op = fields[0]
        if op not in PIN_OPS or len(fields) < 2:
            return
        args = []
        for field in fields[1:]:
            if len(field) <= 16 and NUMBER.fullmatch(field):
                args.append(field.decode("ascii"))
            else:
                args.append("[redacted]")
        stamp = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        summary = f"{op.decode()} {' '.join(args)}"
        self.trace.append(f"{stamp} {direction} #{mid} {summary}")
        if direction == "RX":
            self.last_rx = summary[:240]
        for callback in tuple(self.trace_listeners):
            callback()

    def _schedule_reads(self, pins=POSITIONS, attempt=0):
        # One bounded sequence per pin. Identical replies never restart it.
        loop = asyncio.get_running_loop()
        for pin in pins:
            if old := self._reads.pop(pin, None):
                old.cancel()
            self._reads[pin] = loop.call_later(
                READ_DELAYS[attempt], self._poll, pin, attempt
            )

    def _poll(self, pin, attempt):
        self._reads.pop(pin, None)
        try:
            self._send(20, b"vr\0" + str(pin).encode())
        except OSError:
            return
        if attempt + 1 < len(READ_DELAYS):
            self._schedule_reads((pin,), attempt + 1)
        elif self.quality.get(pin) == "moving":
            self.quality[pin] = "no_response"
            self._notify()

    def _refresh(self, pin, offset=0):
        # Replace outstanding polls. A reply, including the same value, ends retries.
        if old := self._reads.pop(pin, None):
            old.cancel()
        self.quality[pin] = "refreshing"
        self._reads[pin] = asyncio.get_running_loop().call_later(
            REFRESH_DELAYS[0] + offset, self._refresh_attempt, pin, 0
        )

    def _refresh_attempt(self, pin, attempt):
        self._reads.pop(pin, None)
        if not self.connected:
            return
        if attempt < len(REFRESH_DELAYS):
            try:
                self._send(20, b"vr\0" + str(pin).encode())
            except OSError:
                pass
            else:
                delay = (REFRESH_DELAYS[attempt + 1]
                         if attempt + 1 < len(REFRESH_DELAYS) else REPLY_TIMEOUT)
                self._reads[pin] = asyncio.get_running_loop().call_later(
                    delay, self._refresh_attempt, pin, attempt + 1
                )
                return
        self.quality[pin] = "no_response"
        self._notify()

    async def request_positions(self):
        if not self.connected:
            raise ConnectionError("Bed offline")
        for index, pin in enumerate(POSITIONS):
            self._refresh(pin, index * PIN_GAP)
        self._notify()

    def position(self, pin):
        if self.quality.get(pin) in ("no_response", "moving", "refreshing"):
            return None
        return self.values.get(pin)

    def position_details(self, pin):
        return {
            "feedback": self.quality.get(pin, "unknown"),
            "last_received": self.values.get(pin),
            "requested_target": self.targets.get(pin),
        }

    async def set_position(self, pin, value):
        if (type(pin) is not int or pin not in POSITIONS
                or type(value) not in (float, int) or not 0 <= value <= LIMITS[pin]
                or int(value) != value):
            raise ValueError("Invalid Ma Bed motor or position")
        # V14 can move the legs on beds without a table. Require live feedback.
        if not self.connected or pin not in self.values:
            raise ConnectionError("No position received on this connection")
        self._send(20, f"vw\0{pin}\0{int(value)}".encode("ascii"))
        self.targets[pin] = int(value)
        self.quality[pin] = "moving"
        self._schedule_reads((pin,))
        self._notify()
        await asyncio.wait_for(self._active.drain(), 2)

    async def stop_motion(self):
        self._send(20, b"vw\x0041\x001")
        self.targets.clear()
        await self.request_positions()
        await asyncio.wait_for(self._active.drain(), 2)

    def _update(self, body):
        parts = body.split(b"\0")
        if len(parts) < 3 or parts[0] not in (b"vw", b"pw"):
            return
        if not parts[1].isdigit():
            return
        pin, raw = int(parts[1]), parts[2]
        if raw.isdigit():
            value = int(raw)
        elif pin == 14 and NUMBER.fullmatch(raw):
            # Ma Bed 2 reports fractional positions after stopping mid-travel.
            value = float(raw)
        else:
            return
        if pin == 15 and value in POSITIONS and self.connected:
            self._refresh(value)
            self._notify()
            return
        if not 0 <= value <= LIMITS.get(pin, -1):
            return
        changed = self.values.get(pin) != value
        pending = self.quality.get(pin) in ("moving", "refreshing", "no_response")
        if changed or pending:
            self.values[pin] = value
            if pin in POSITIONS:
                self.targets.pop(pin, None)
                self.quality[pin] = "received"
                if pending:
                    if timer := self._reads.pop(pin, None):
                        timer.cancel()
                elif self.connected:
                    self._schedule_reads((pin,))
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
                elif kind in (16, 20):
                    self._trace_pin("RX", mid, body)
                    if kind == 20:
                        self._update(body)
                await asyncio.wait_for(writer.drain(), 5)
        except (OSError, asyncio.IncompleteReadError, ValueError):
            pass
        finally:
            self._clients.discard(writer)
            writer.close()
            if self._active is writer:
                self._activate(None)
