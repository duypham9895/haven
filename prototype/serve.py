"""Serve the design prototype and a read-only projection of the local catalog."""
from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent
STATE = ROOT.parent / "state.json"
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/assets/landscape.webp": ("assets/landscape.webp", "image/webp"),
}
for filename in ("style.css", "cases.css", "ledger.css"):
    ASSETS["/" + filename] = (filename, "text/css; charset=utf-8")
for filename in ("app.js", "demo.js", "ledger.js", "cases.js", "overview.js"):
    ASSETS["/" + filename] = (filename, "text/javascript; charset=utf-8")

GROUPS = {
    "Mo coi": "Mồ côi",
    "Benh hiem ngheo": "Bệnh hiểm nghèo",
    "Khuyet tat": "Khuyết tật",
    "Ngheo kho": "Nghèo khó",
    "Tai nan": "Tai nạn",
}
PROVINCES = {
    "TP. Hồ Chí Minh": "Hồ Chí Minh",
    "Thành phố Hồ Chí Minh": "Hồ Chí Minh",
    "Đăk Nông": "Đắk Nông",
    "Bà Rịa – Vũng Tàu": "Bà Rịa - Vũng Tàu",
}


def label(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    return value.strip() or None


def source_date(value: object) -> str | None:
    text = label(value)
    if text:
        try:
            return datetime.strptime(text, "%d-%m-%Y").date().isoformat()
        except ValueError:
            try:
                return date.fromisoformat(text).isoformat()
            except ValueError:
                pass
    return None


def utc_stamp(value: object) -> str | None:
    text = label(value)
    if text:
        try:
            stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if stamp.tzinfo:
                return stamp.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
        except ValueError:
            pass
    return None


def source_url(value: object) -> str | None:
    text = label(value)
    if text and re.fullmatch(r"https://maiamgiadinhviet\.vn/(?:hoan-canh|hoancanh)/[a-zA-Z0-9-]+/?", text):
        return text
    return None


def catalog(source: Path) -> dict:
    state = json.loads(source.read_text(encoding="utf-8"))
    entries = state.get("entries")
    as_of = utc_stamp(state.get("last_success_utc"))
    if not isinstance(entries, dict) or not entries or not as_of:
        raise ValueError("Incomplete source catalog")

    cases = []
    for key, entry in entries.items():
        if not isinstance(entry, dict) or entry.get("status") not in {"active", "vanished"}:
            raise ValueError("Unexpected case record")
        render = entry["render"]
        province = label(render.get("tinh_thanh"))
        group = label(render.get("nhom_hoan_canh"))
        episode = str(entry.get("episode_no") or "").strip()
        cases.append({
            "id": key,
            "name": label(entry.get("name")) or f"Hồ sơ {key}",
            "episode": int(episode) if episode.isascii() and episode.isdigit() else None,
            "date": source_date(entry.get("published_date")),
            "province": PROVINCES.get(province, province),
            "group": GROUPS.get(group, group),
            "status": entry["status"],
            "review": bool(render.get("needs_review")),
            "url": source_url(entry.get("url")),
            "verified": utc_stamp(entry.get("last_fetched_ok")),
        })
    return {"mode": "local", "asOf": as_of, "cases": cases}


class Handler(BaseHTTPRequestHandler):
    def send_body(self, code: HTTPStatus, content_type: str, body: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def message(self, status: HTTPStatus, text: str) -> None:
        self.send_body(status, "application/json; charset=utf-8", json.dumps({"error": text}, ensure_ascii=False).encode())

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        port = self.server.server_port
        hosts = {f"localhost:{port}", f"127.0.0.1:{port}"}
        if port == 80:
            hosts.update(("localhost", "127.0.0.1"))
        if self.headers.get("Host") not in hosts:
            self.message(HTTPStatus.FORBIDDEN, "Địa chỉ ngoài bản thử trên máy.")
            return
        try:
            path = urlsplit(self.path).path
        except ValueError:
            self.message(HTTPStatus.BAD_REQUEST, "Đường dẫn không hợp lệ.")
            return
        if path == "/catalog.json":
            origin = self.headers.get("Origin")
            if self.headers.get("Sec-Fetch-Site") == "cross-site" or (origin and origin != "http://" + self.headers["Host"]):
                self.message(HTTPStatus.FORBIDDEN, "Danh mục chỉ dành cho giao diện trên máy.")
                return
            try:
                data = catalog(STATE)
            except (OSError, ValueError, TypeError, AttributeError, KeyError):
                self.message(HTTPStatus.SERVICE_UNAVAILABLE, "Chưa đọc được danh mục từ bản đồng bộ trên máy.")
                return
            self.send_body(HTTPStatus.OK, "application/json; charset=utf-8", json.dumps(data, ensure_ascii=False).encode())
            return
        asset = ASSETS.get(path)
        if not asset:
            self.message(HTTPStatus.NOT_FOUND, "Không tìm thấy nội dung.")
            return
        filename, content_type = asset
        file = ROOT / filename
        try:
            if file.resolve() != file:
                raise FileNotFoundError
            body = file.read_bytes()
        except OSError:
            self.message(HTTPStatus.NOT_FOUND, "Không tìm thấy nội dung.")
            return
        self.send_body(HTTPStatus.OK, content_type, body)

    def log_message(self, *_args) -> None:
        # User-entered searches and profile IDs need no access log.
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8786, help="Cổng localhost (mặc định 8786)")
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
