import asyncio
import unittest

from custom_components.mabed.server import BedServer, read_frame

TOKEN = "a" * 32


class TestServer(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.server = BedServer(TOKEN)
        self.port = await self.server.start(0, "127.0.0.1")
        self.addAsyncCleanup(self.server.close)

    async def connect(self, token=TOKEN):
        reader, writer = await asyncio.open_connection("127.0.0.1", self.port)
        self.addCleanup(writer.close)
        writer.write(b"\x1d\x00\x01\x00\x20" + token.encode())
        if token == TOKEN:
            await self.ack(reader)
        return reader, writer

    async def ack(self, reader):
        self.assertEqual(await asyncio.wait_for(reader.readexactly(5), 1), b"\0\0\1\0\xc8")

    async def test_auth(self):
        reader, _ = await self.connect("b" * 32)
        self.assertEqual(await asyncio.wait_for(reader.read(), 1), b"")
        self.assertFalse(self.server.connected)

    async def test_status(self):
        reader, writer = await self.connect()
        writer.write(b"\0\0\1\0\xc8\6\0\1\0\0")
        await self.ack(reader)
        for body in (b"vw\x0011\x0030", b"pw\x0013\x0045", b"vw\x0011\x0081",
                     b"vw\x0052\x000", b"vw\x0061\x001", b"vw\x0014\x00850", b"pw\x0014\x00851"):
            writer.write(b"\x14\0\1\0" + bytes([len(body)]) + body)
            await self.ack(reader)
        self.assertEqual(self.server.values, {11: 30, 13: 45, 14: 850, 52: 0, 61: 1})

    async def test_position_reads(self):
        from unittest.mock import patch

        async def expect(pins):
            for pin in pins:
                kind, _, body = await asyncio.wait_for(read_frame(reader), 1)
                self.assertEqual((kind, body), (20, b"vr\0" + str(pin).encode()))

        with patch("custom_components.mabed.server.READ_DELAYS", (0.05, 0.05)):
            reader, writer = await self.connect()
            await expect([11, 13, 14] * 2)
            self.assertFalse(self.server._reads)

            for value in (850, 320, 320):
                writer.write(b"\x14\0\1\0\x09vw\x0014\0" + str(value).encode())
                await self.ack(reader)
                if value == 850:
                    await expect([14])
            self.assertEqual(self.server.values[14], 320)
            await expect([14, 14])
            self.assertFalse(self.server._reads)
            await self.server.stop_motion()
            self.assertEqual((await read_frame(reader))[2], b"vw\x0041\x001")
            await expect([11, 13, 14])
            disconnected = asyncio.Event()
            self.server.listeners.add(disconnected.set)
            writer.close()
            await asyncio.wait_for(disconnected.wait(), 1)
            self.assertFalse(self.server._reads)

    async def test_stop_reconnect(self):
        with self.assertRaises(ConnectionError):
            await self.server.stop_motion()
        reader, writer = await self.connect()
        writer.write(b"\x14\0\1\0\7vw\x0011\x001")
        await self.ack(reader)
        await self.server.stop_motion()
        self.assertEqual(await asyncio.wait_for(read_frame(reader), 1), (20, 1, b"vw\x0041\x001"))
        other, new = await self.connect()
        self.assertEqual(await asyncio.wait_for(reader.read(), 1), b"")
        self.assertEqual(self.server.values, {})
        new.write(b"\6\0\1\0\0")
        await self.ack(other)

    async def test_trace(self):
        reader, writer = await self.connect()
        self.assertFalse(self.server.trace)
        for body in (b"vw\x0015\x00-12.5", b"vw\x0015\x00-12.5",
                     b"pw\x0014\x00900", b"vr\x001\x002\x003",
                     b"vw\x0099\x00secret\x00" + TOKEN.encode()):
            writer.write(b"\x14\0\1\0" + bytes([len(body)]) + body)
            await self.ack(reader)
        await self.server.request_positions()
        for _ in range(3):
            await asyncio.wait_for(read_frame(reader), 1)
        events = list(self.server.trace)
        self.assertEqual(len(events), 8)
        self.assertTrue(all(e.endswith("RX #1 vw 15 -12.5") for e in events[:2]))
        self.assertTrue(events[2].endswith("pw 14 900"))
        self.assertTrue(events[3].endswith("vr 1 2 3"))
        self.assertTrue(events[4].endswith("vw 99 [redacted] [redacted]"))
        self.assertTrue(events[-1].endswith("TX #3 vr 14"))
        self.assertNotIn(TOKEN, str(events))
        self.assertEqual(self.server.values, {})
        for i in range(301):
            self.server._trace_pin("RX", i, b"vw\x0014\x0020")
        self.assertEqual(len(self.server.trace), 300)
        self.assertIn("RX #1 ", self.server.trace[0])

    async def test_fractional_table_stop(self):
        reader, writer = await self.connect()
        for raw, expected in [(b"425.957", 425.957), (b"0", 0), (b"350.638", 350.638)]:
            body = b"vw\x0014\0" + raw
            writer.write(b"\x14\0\1\0" + bytes([len(body)]) + body)
            await self.ack(reader)
            self.assertEqual(self.server.values[14], expected)
        for raw in (b"-0.01", b"850.001", b"NaN", b"inf", b"3.5.1", b""):
            self.server._update(b"pw\x0014\0" + raw)
        self.server._update(b"vw\x0011\x0018.5")
        self.assertEqual(self.server.values, {14: 350.638})

    async def test_position_commands(self):
        reader, writer = await self.connect()
        with self.assertRaises(ConnectionError):
            await self.server.set_position(14, 100)
        for pin, limit in ((11, 80), (13, 45), (14, 850)):
            self.server._update(b"vw\0" + str(pin).encode() + b"\x001")
            for invalid in (-1, limit + 1, 1.25, float("nan"), float("inf"), True):
                with self.assertRaises(ValueError):
                    await self.server.set_position(pin, invalid)
            for target in (0, limit):
                await self.server.set_position(pin, float(target))
                kind, _, data = await asyncio.wait_for(read_frame(reader), 1)
                self.assertEqual((kind, data), (20, b"\0".join([b"vw", str(pin).encode(), str(target).encode()])))
                self.assertEqual(self.server.values[pin], 1)
        with self.assertRaises(ValueError):
            await self.server.set_position(41, 1)
        other, new = await self.connect()
        with self.assertRaises(ConnectionError):
            await self.server.set_position(11, 10)
        new.write(b"\6\0\1\0\0")
        await self.ack(other)

    async def test_v15_refresh(self):
        reader, writer = await self.connect()
        for pin in (11, 13, 14):
            body = b"vw\x0015\0" + str(pin).encode()
            writer.write(b"\x14\0\1\0" + bytes([len(body)]) + body)
            await self.ack(reader)
            kind, _, data = await asyncio.wait_for(read_frame(reader), 1)
            self.assertEqual((kind, data), (20, b"vr\0" + str(pin).encode()))
            self.assertIsNone(self.server.position(pin))
            self.server._update(b"vw\0" + str(pin).encode() + b"\x001")
            self.assertEqual(self.server.position(pin), 1)
            self.assertNotIn(pin, self.server._reads)
        self.server._update(b"vw\x0015\x0041")
        self.assertFalse(self.server._reads)

    async def test_manual_retry_only_missing(self):
        from unittest.mock import patch
        from custom_components.mabed import server

        reader, writer = await self.connect()
        self.server._update(b"vw\x0014\x00350.638")
        with patch.multiple(server, REFRESH_DELAYS=(0.02, 0.12, 0.12),
                            PIN_GAP=0.03, REPLY_TIMEOUT=0.04):
            await self.server.request_positions()
            for pin in (11, 13, 14, 13, 13):
                kind, _, body = await asyncio.wait_for(read_frame(reader), 1)
                self.assertEqual((kind, body), (20, b"vr\0" + str(pin).encode()))
                if pin == 11:
                    self.server._update(b"vw\x0011\x0020")
                if pin == 14:
                    self.server._update(b"vw\x0014\x00350.638")
            done = asyncio.Event()
            self.server.listeners.add(done.set)
            await asyncio.wait_for(done.wait(), 1)
            self.assertFalse(self.server._reads)
            self.assertEqual(self.server.quality[13], "no_response")
            self.assertIsNone(self.server.position(13))
            self.assertEqual(self.server.position(14), 350.638)
            self.server._update(b"vw\x0013\x000")
            self.assertEqual(self.server.position(13), 0)
