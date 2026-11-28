"""Offline checks for the local projection and the distributable fictional catalog."""
from collections import Counter
from contextlib import closing
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch

import serve


def write_source(path):
    state = {
        "last_success_utc": "2026-11-27T02:43:12+00:00",
        "entries": {
            "example": {
                "name": "Nhà minh họa", "episode_no": "3", "published_date": "17-10-2022",
                "status": "vanished", "url": "https://maiamgiadinhviet.vn/hoancanh/vi-du/",
                "last_fetched_ok": "2026-11-25T09:00:00+07:00",
                "accounts": ["PRIVATE-EXAMPLE"],
                "render": {
                    "tinh_thanh": "TP. Hồ Chí Minh", "nhom_hoan_canh": "Mo coi",
                    "account_number": "PRIVATE-EXAMPLE", "needs_review": "PRIVATE-EXAMPLE",
                    "story": "PRIVATE-EXAMPLE",
                },
            },
        },
    }
    path.write_text(json.dumps(state), encoding="utf-8")


class CatalogTest(unittest.TestCase):
    def test_allowlisted_projection(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source.json"
            write_source(source)
            result = serve.catalog(source)
        self.assertEqual(result["asOf"], "2026-11-27T02:43:12Z")
        self.assertEqual(result["mode"], "local")
        self.assertEqual(result["cases"], [{
            "id": "example", "name": "Nhà minh họa", "episode": 3, "date": "2022-10-17",
            "province": "Hồ Chí Minh", "group": "Mồ côi", "status": "vanished",
            "review": True, "url": "https://maiamgiadinhviet.vn/hoancanh/vi-du/",
            "verified": "2026-11-25T02:00:00Z",
        }])
        self.assertNotIn("PRIVATE-EXAMPLE", json.dumps(result))

    def test_optional_dates_and_official_urls(self):
        self.assertIsNone(serve.source_date("31-02-2026"))
        self.assertIsNone(serve.source_date(None))
        self.assertIsNone(serve.utc_stamp("2026-11-27"))
        for path in ("/hoan-canh/", "/hoancanh/"):
            source = "https://maiamgiadinhviet.vn" + path + "minh-hoa"
            self.assertEqual(serve.source_url(source), source)
        self.assertIsNone(serve.source_url("https://example.org/hoan-canh/minh-hoa"))

    def test_server_has_no_directory_or_source_routes(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "source.json"
            server = ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()

            def request(path, headers=None):
                with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=3)) as client:
                    client.request("GET", path, headers=headers or {})
                    response = client.getresponse()
                    return response.status, dict(response.getheaders()), response.read()

            try:
                with patch.object(serve, "STATE", source):
                    self.assertEqual(request("/catalog.json")[0], 503)
                    write_source(source)
                    code, headers, response = request("/catalog.json")
                    self.assertEqual(code, 200)
                    self.assertEqual(json.loads(response)["mode"], "local")
                    self.assertEqual(headers["Cache-Control"], "no-store")
                    self.assertNotIn("Access-Control-Allow-Origin", headers)
                    self.assertEqual(request("/catalog.json", {"Host": "untrusted.invalid"})[0], 403)
                    self.assertEqual(request("/catalog.json", {"Origin": "https://example.org"})[0], 403)
                    for path in ("/serve.py", "/state.json", "/.git/config", "/assets/"):
                        self.assertEqual(request(path)[0], 404)
                    self.assertEqual(request("/demo.js")[0], 200)
            finally:
                server.shutdown()
                thread.join()
                server.server_close()

    @unittest.skipUnless(shutil.which("node"), "Node.js required to run the demo fixture")
    def test_demo_distribution_and_identity(self):
        result = subprocess.run(
            ["node", "-e", "global.window={};require('./demo.js');process.stdout.write(JSON.stringify(window.MAIAM_DEMO));"],
            cwd=Path(__file__).resolve().parent, capture_output=True, check=True, text=True,
        )
        dataset = json.loads(result.stdout)
        cases = dataset["cases"]
        self.assertEqual(dataset["mode"], "demo")
        self.assertEqual(len(cases), 624)
        self.assertEqual(len({row["id"] for row in cases}), 624)
        self.assertEqual(len({row["name"] for row in cases}), 609)
        self.assertEqual(len({row["episode"] for row in cases}), 208)
        self.assertEqual(sum(row["province"] is None for row in cases), 134)
        self.assertEqual(sum(row["group"] is None for row in cases), 3)
        self.assertEqual(sum(row["group"] == "Mồ côi" for row in cases), 500)
        self.assertEqual(sum(row["review"] for row in cases), 24)
        self.assertTrue(all(row["url"] is None for row in cases))
        self.assertEqual(
            Counter((row["date"] or "")[:4] for row in cases),
            {"2022": 36, "2023": 155, "2024": 148, "2025": 148, "2026": 134, "": 3},
        )


if __name__ == "__main__":
    unittest.main()
