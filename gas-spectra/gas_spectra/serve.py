"""Run the web page on this computer: the files in public/ and every endpoint in `web.ROUTES`, on one port.

    uv run python -m gas_spectra.serve

The page then opens at http://localhost:8000. On Vercel, public/ is served as it is and each endpoint is its own
function in api/; this server puts the two together so nothing else is needed to try the tool.
"""

from __future__ import annotations

import argparse
import mimetypes
import urllib.parse
from collections.abc import Callable
from http.server import ThreadingHTTPServer
from pathlib import Path

from . import web

PUBLIC = Path(__file__).resolve().parent.parent / "public"
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("font/woff2", ".woff2")


class LocalHandler(web.JsonHandler):
    """The endpoints under /api/, and the page's own files from public/ for everything else."""

    def endpoint(self) -> Callable[[dict], web.Answer] | None:
        return web.ROUTES.get(urllib.parse.urlsplit(self.path).path.rstrip("/"))

    def do_GET(self) -> None:  # noqa: N802 (the name BaseHTTPRequestHandler calls)
        if self.endpoint() is None:
            self._send_file()
        else:
            self.answer(b"")

    def _send_file(self) -> None:
        wanted = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path).lstrip("/") or "index.html"
        path = (PUBLIC / wanted).resolve()
        if not path.is_relative_to(PUBLIC) or not path.is_file():
            self.send_json(web.NOT_FOUND, {"error": "Nothing here."})
            return
        data = path.read_bytes()
        self.send_response(web.OK)
        self.send_header("Content-Type", mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)


def server(port: int = 8000, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), LocalHandler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Infrared Gas Spectra Viewer on this computer.")
    parser.add_argument("--port", type=int, default=8000)
    port = parser.parse_args().port
    with server(port) as running:
        print(f"Infrared Gas Spectra Viewer is at http://localhost:{port} (Ctrl+C stops it)")  # noqa: T201
        running.serve_forever()


if __name__ == "__main__":
    main()
