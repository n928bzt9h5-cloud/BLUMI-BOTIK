import asyncio
import gzip
import importlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer

os.environ["BOT_TOKEN"] = "123456789:localtest_token_abcdefghijklmnopqrstuvwxyz"
os.environ["DB_PATH"] = ":memory:"
bot = importlib.import_module(os.environ.get("TEST_BOT_MODULE", "blumi_bot"))


class BotResourceTests(unittest.IsolatedAsyncioTestCase):
    async def test_static_html_gzip_and_cache_revalidation(self):
        with tempfile.TemporaryDirectory() as root:
            file=Path(root)/"index.html"
            payload=b"<html>same content</html>"*1000
            file.write_bytes(payload)
            file.with_suffix(".html.gz").write_bytes(gzip.compress(payload))
            app=web.Application();app.router.add_get("/",bot._mini_h_index)
            with patch.object(bot,"MINI_HTML_PATH",file):
                async with TestClient(TestServer(app)) as client:
                    async with client.get("/",headers={"Accept-Encoding":"gzip"}) as response:
                        self.assertEqual(response.status,200)
                        self.assertEqual(response.headers["Content-Encoding"],"gzip")
                        self.assertEqual(await response.read(),payload)
                        etag=response.headers["ETag"]
                    async with client.get("/",headers={"Accept-Encoding":"gzip","If-None-Match":etag}) as response:
                        self.assertEqual(response.status,304)

if __name__=="__main__":
    unittest.main()
