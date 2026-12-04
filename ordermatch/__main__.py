"""Run the OrderMatch dashboard or replay an event file in the terminal."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path

from .engine import replay
from .examples import SCENARIOS

STATIC = Path(__file__).with_name("static")
ASSETS = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
          "/app.js": ("app.js", "text/javascript")}
MAX_BYTES = 65_536


def strict_json(raw):
    def reject_constant(value):
        raise ValueError(f"{value} is not a valid JSON number.")
    return json.loads(raw, parse_constant=reject_constant)


class Workshop(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(8)

    def reply(self, status, body, media="application/json"):
        self.send_response(status)
        self.send_header("Content-Type", media + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def data(self, status, payload):
        self.reply(status, json.dumps(payload, allow_nan=False).encode())

    def local(self):
        if self.headers.get("Host", "").split(":")[0].lower() in ("localhost", "127.0.0.1"):
            return True
        self.data(403, {"error": "Open OrderMatch on localhost."})
        return False

    def do_GET(self):
        if not self.local():
            return
        if self.path in ASSETS:
            path, media = ASSETS[self.path]
            self.reply(200, (STATIC / path).read_bytes(), media)
            return
        prefix = "/api/scenarios/"
        if self.path.startswith(prefix) and (name := self.path[len(prefix):]) in SCENARIOS:
            scenario = SCENARIOS[name]
            self.data(200, {**scenario, **replay(scenario["commands"])})
        else:
            self.data(404, {"error": "Page not found."})

    def do_POST(self):
        if not self.local():
            return
        if self.path != "/api/replay":
            self.data(404, {"error": "Page not found."})
            return
        if self.headers.get_content_type() != "application/json":
            self.data(415, {"error": "Send application/json."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= MAX_BYTES:
                self.data(413, {"error": "Replay settings must fit within 64 KiB."})
                return
            payload = strict_json(self.rfile.read(length))
            if not isinstance(payload, dict) or set(payload) != {"commands"}:
                raise ValueError("Provide a JSON object with a commands list.")
            report = replay(payload["commands"])
        except (ValueError, RecursionError) as error:
            self.data(400, {"error": str(error)})
        except TimeoutError:
            self.data(408, {"error": "Replay input took too long."})
        else:
            self.data(200, report)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    serve = commands.add_parser("serve")
    serve.add_argument("--port", type=int, default=8162)
    run = commands.add_parser("replay")
    run.add_argument("--scenario", choices=SCENARIOS, default="fifo")
    run.add_argument("--file", type=Path, help="Read a JSON array and replay it instead of the scenario")
    args = parser.parse_args()
    if args.action == "replay":
        try:
            if args.file:
                with args.file.open("rb") as source:
                    raw = source.read(MAX_BYTES + 1)
                if len(raw) > MAX_BYTES:
                    raise ValueError("Replay settings must fit within 64 KiB.")
                events = strict_json(raw)
            else:
                events = SCENARIOS[args.scenario]["commands"]
            print(json.dumps(replay(events), indent=2, allow_nan=False))
        except (OSError, RecursionError, ValueError) as error:
            parser.error(str(error))
    else:
        with ThreadingHTTPServer(("127.0.0.1", args.port), Workshop) as server:
            print(f"OrderMatch is running at http://127.0.0.1:{server.server_port}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
