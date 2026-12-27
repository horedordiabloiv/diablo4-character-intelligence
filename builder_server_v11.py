"""Loopback only. A single writer owns the local revision file."""

import json
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from builder_v11 import ROOT, definitions, evaluate, compare
from barbarian import Barbarian
from manager import Store

CLASSES = {Barbarian.key: Barbarian}


class Application:
    def __init__(self, folder, extension=None, authorize=False):
        self.packs = {}
        self.pins = {}
        self.seeds = json.loads((ROOT / "characters.json").read_text())
        demo = definitions()
        self.default = demo["revision"]
        self.install(demo, CLASSES, {})
        if extension:
            data, classes, panels, records = extension.register(authorize)
            self.install(data, classes, panels)
            self.seeds.extend(records)
        self.store = Store(folder, self.seeds)

    def install(self, data, classes, panels):
        key = data["revision"]
        if key in self.packs or data["schema"] != 1 or not data["applicability"]:
            raise ValueError("Invalid pack")
        if data["client"] != data["reference"] and data.get("qualification") != [
            data["client"],
            data["reference"],
            "provisional",
        ]:
            raise ValueError("Unqualified pack")
        self.pins[key] = hashlib.sha256(
            json.dumps(data, sort_keys=True).encode()
        ).hexdigest()
        self.packs[key] = data, classes, panels

    def catalog(self):
        return dict(
            default=self.default,
            rows=self.store.history(),
            packs={
                key: dict(
                    client=d["client"],
                    mechanics=key,
                    classes=d["classes"],
                    panels=panels,
                )
                for key, (d, classes, panels) in self.packs.items()
            },
        )

    def calculate(self, c):
        if c["mechanics"] not in self.packs:
            raise ValueError("Mechanics pack unavailable")
        data, classes, _ = self.packs[c["mechanics"]]
        if (
            self.pins[c["mechanics"]]
            != hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        ):
            raise ValueError("Installed mechanics changed")
        if c.get("profile") is not None:
            record = next(
                (
                    v
                    for v in self.store.history()
                    if v["id"] == c["id"] and v["revision"] == c["revision"]
                ),
                None,
            )
            if record is None or any(
                c.get(k) != record.get(k)
                for k in ("profile", "client", "mechanics", "parent", "previous")
            ):
                raise ValueError("Unknown imported profile or ancestry")
        return calculate(c, data, classes)


def calculate(c, data, classes=CLASSES):
    plugin = classes.get(c["class"])
    return evaluate(c, c["scenario"], data, plugin() if plugin else None)


class Handler(BaseHTTPRequestHandler):
    def send(self, status, value, html=False):
        raw = value if html else json.dumps(value, allow_nan=False).encode()
        self.send_response(status)
        self.send_header(
            "Content-Type",
            ("text/html" if html else "application/json") + "; charset=utf-8",
        )
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(raw)

    def allowed(self):
        host = "127.0.0.1:" + str(self.server.server_port)
        return self.headers.get("Host") == host and self.headers.get("Origin") in (
            None,
            "http://" + host,
        )

    def do_GET(self):
        if not self.allowed():
            return self.send(403, "Local origin required")
        if self.path == "/panels.js":
            raw = (ROOT / "panels.js").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript; charset=utf-8")
            self.end_headers()
            return self.wfile.write(raw)
        if self.path == "/":
            return self.send(200, (ROOT / "builder_v11.html").read_bytes(), True)
        if self.path == "/catalog":
            return self.send(200, self.server.app.catalog())
        self.send(404, "Unknown path")

    def do_POST(self):
        if not self.allowed() or self.headers.get_content_type() != "application/json":
            return self.send(403, "Local JSON required")
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 1024 * 1024:
                raise ValueError("Invalid request size")
            body = json.loads(self.rfile.read(size))
            c = body["draft"]
            if self.path == "/evaluate":
                result = self.server.app.calculate(c)
                if body.get("before"):
                    try:
                        result["changes"] = compare(
                            self.server.app.calculate(body["before"]), result
                        )
                    except ValueError as e:
                        result["comparison_hold"] = str(e)
                return self.send(200, result)
            if self.path in ("/save", "/copy", "/new"):
                if not c["name"].strip() or not c["class"].strip():
                    raise ValueError("Enter a name and class")
                if c.get("profile") is not None and self.path == "/new":
                    raise ValueError("Copy an imported profile")
                if c["mechanics"] in self.server.app.packs:
                    self.server.app.calculate(c)
                else:
                    raise ValueError("Load the compatible pack before saving")
                return self.send(200, self.server.app.store.save(c, self.path[1:]))
            self.send(404, "Unknown action")
        except (
            ValueError,
            TypeError,
            KeyError,
            AttributeError,
            ArithmeticError,
            RecursionError,
            IndexError,
        ) as e:
            self.send(400, str(e))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--measurements", action="store_true")
    parser.add_argument("--extension", help="Trusted installed Python rules package")
    parser.add_argument("--store", default=ROOT / ".local")
    options = parser.parse_args()
    import importlib

    extension = (
        importlib.import_module(options.extension) if options.extension else None
    )
    with HTTPServer(("127.0.0.1", options.port), Handler) as server:
        server.app = Application(options.store, extension, options.measurements)
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()
