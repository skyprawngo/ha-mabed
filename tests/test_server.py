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
