"""Loopback only. A single writer owns the local revision file."""

import json
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from builder_v11 import ROOT, definitions, evaluate, compare
from barbarian import Barbarian
from manager import Store
import configuration
import exact_json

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

    def saved(self, identity, revision):
        if type(revision) is int:
            for row in self.store.history():
                if row["id"] == identity and row["revision"] == revision:
                    return row
        raise ValueError("Unknown saved revision")

    def export(self, selection):
        configuration.reference(selection)
        return configuration.export_saved(self.saved(selection["id"], selection["revision"]))

    def import_file(self, raw):
        draft = configuration.read_document(raw)
        if not self.unavailable(draft):
            self._evaluate(draft)
        return self.store.save(draft, "new", validate_record=configuration.export_saved)

    def unavailable(self, c):
        if c["mechanics"] not in self.packs:
            return "Mechanics pack unavailable"
        data, _, _ = self.packs[c["mechanics"]]
        if (
            self.pins[c["mechanics"]]
            != hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()
        ):
            raise ValueError("Installed mechanics changed")
        if data["client"] != c["client"]:
            return "Incompatible game client"
        if "imported_from" in c:
            if c.get("profile") is not None:
                return "Portable profile has no trusted local binding"
            if "stats" not in data:
                return "Shared definitions unavailable for this configuration"
            for slot, item in c["assignments"].items():
                if item is not None and slot not in data["slots"]:
                    return "Equipped slot unavailable: " + slot
        return None

    def check_draft(self, c):
        if type(c["revision"]) is not int or not isinstance(c["id"], str):
            raise ValueError("Invalid identity")
        protected = ("profile", "parent", "previous", "imported_from", "import_origin")
        if c["id"]:
            record = self.saved(c["id"], c["revision"])
            if any((k in c) != (k in record) or c.get(k) != record.get(k)
                   for k in (*protected, "client", "mechanics")):
                raise ValueError("Changed profile, versions or ancestry")
        elif c["revision"] != 0 or any(k in c for k in protected):
            raise ValueError("Invalid new character metadata")
        if "imported_from" in c:
            if configuration.LOCAL.intersection(c) - {"id", "revision", *protected}:
                raise ValueError("Unexpected local metadata on imported draft")
            configuration.validate({k: v for k, v in c.items() if k not in configuration.LOCAL})

    def save(self, draft, action):
        if (action == "new") != (draft["id"] == ""):
            raise ValueError("Select a saved revision or create a new character")
        if not draft["name"].strip() or not draft["class"].strip():
            raise ValueError("Enter a name and class")
        self.check_draft(draft)
        reason = self.unavailable(draft)
        if not reason:
            self._evaluate(draft)
        elif "imported_from" not in draft:
            raise ValueError(reason)
        check = configuration.export_saved if "imported_from" in draft else None
        return self.store.save(draft, action, validate_record=check)

    def calculate(self, c):
        self.check_draft(c)
        reason = self.unavailable(c)
        if reason:
            raise ValueError("Calculation held: " + reason)
        return self._evaluate(c)

    def _evaluate(self, c):
        data, classes, _ = self.packs[c["mechanics"]]
        if "imported_from" in c and c["mechanics"] != self.default:
            # No extension privileges flow from portable input.
            classes = {}
        return calculate(c, data, classes)


def calculate(c, data, classes=CLASSES):
    plugin = classes.get(c["class"])
    return evaluate(c, c["scenario"], data, plugin() if plugin else None)


class Handler(BaseHTTPRequestHandler):
    def send(self, status, value, html=False):
        raw = value if isinstance(value, bytes) else exact_json.dumps(value).encode()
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
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError("Incomplete request")
            if self.path == "/import":
                return self.send(200, self.server.app.import_file(raw))
            body = exact_json.loads(raw.decode("utf8"))
            if self.path == "/export":
                return self.send(200, self.server.app.export(body))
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
                return self.send(200, self.server.app.save(c, self.path[1:]))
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
