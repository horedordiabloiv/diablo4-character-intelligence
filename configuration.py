"""Portable source inputs. No code, saved lineage or installed capabilities."""

import re
from decimal import Decimal, InvalidOperation

from builder_v11 import equipped
from exact_json import dumps, loads

FORMAT = "character-builder/configuration"
MAX_BYTES = 256 * 1024
SECTIONS = {"base", "equipment", "assignments", "skills", "paragon", "scenario", "class_config"}
REQUIRED = SECTIONS | {"schema", "name", "class", "client", "mechanics"}
OPTIONAL = {
    "profile", "conditions", "difficulty", "environment", "skill_budget",
    "point_budget", "paragon_limit", "gear_overrides", "attachments", "glyphs",
    "extensions",
}
# Only recognized inputs may cross the boundary. Fail closed on new fields.
LOCAL = {
    "id", "revision", "locked", "parent", "previous", "imported_from", "import_origin",
    "inventory_digest", "metadata", "receipt", "receipts", "results", "outputs",
    "derived", "totals", "observations", "measurements", "authorize", "credentials",
    "token", "secret", "password", "api_key",
}
RESERVED = (LOCAL - {"id", "revision"}) | {
    "__proto__", "constructor", "prototype", "authorization", "secrets",
    "access_token", "measurement", "extension", "enable_measurements",
    "observation", "observed_totals", "derived_totals", "measurement_overrides",
    "authorized", "runtime", "private_key", "api_token", "overrides",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def label(value, field):
    require(isinstance(value, str) and value.strip() and len(value) <= 256
            and all(ord(ch) >= 32 and not 0xD800 <= ord(ch) <= 0xDFFF for ch in value), f"Invalid {field} (use 1–256 printable characters)")


def mapping(value, field):
    require(isinstance(value, dict), f"{field} must be an object")
    return value


def check_tree(value, depth=0):
    require(depth <= 32, "Configuration exceeds 32 levels")
    count = 1
    if isinstance(value, dict):
        for key, child in value.items():
            label(key, "field name")
            require(key.lower() not in RESERVED, "Reserved local or unsafe field: " + key)
            count += check_tree(child, depth + 1)
    elif isinstance(value, list):
        for child in value:
            count += check_tree(child, depth + 1)
    elif isinstance(value, str):
        require(len(value) <= 16384, "Text field exceeds 16384 characters")
        value.encode("utf8")
    elif value is not None and type(value) is not bool:
        number(value, "number")
    require(count <= 10000, "Configuration exceeds 10000 values")
    return count


def number(value, field):
    if value is None:
        return
    try:
        require(type(value) in (int, float, Decimal, str) and len(str(value)) <= 100,
                f"Expected decimal or null in {field}")
        require(re.fullmatch(r"[+-]?(?:[0-9]+(?:[.][0-9]*)?|[.][0-9]+)(?:[eE][+-]?[0-9]+)?", str(value)),
                f"Expected decimal or null in {field}")
        n = Decimal(str(value))
        require(n.is_finite() and -100 <= n.adjusted() <= 40, f"Out of range in {field}")
    except InvalidOperation:
        raise ValueError(f"Invalid decimal in {field}") from None


def rank(value, field):
    require(value is None or type(value) is int and value >= 0,
            f"{field} must be a nonnegative integer or null")


def effect(obj, item):
    mapping(obj, "Item or Paragon node")
    if item:
        label(obj.get("slot"), "item slot")
        if obj.get("unique") is not None:
            label(obj["unique"], "unique identity")
        bounds = obj.get("range")
        if bounds is not None:
            require(isinstance(bounds, list) and len(bounds) == 2
                    and all(type(n) in (int, float, Decimal) for n in bounds)
                    and 0 <= bounds[0] <= bounds[1], "Invalid item range")
    if "when" in obj:
        label(obj["when"], "condition")
    stats = mapping(obj.get("stats"), "stats")
    for v in stats.values():
        number(v, "stats")
    for key, v in mapping(obj.get("lines", {}), "lines").items():
        require(key not in stats and isinstance(v, str), "Expected one text line per stat")
    for v in mapping(obj.get("grants", {}), "grants").values():
        rank(v, "grant")


def validate(c):
    mapping(c, "configuration")
    missing = REQUIRED - c.keys()
    extra = c.keys() - REQUIRED - OPTIONAL
    require(not missing, "Missing configuration fields: " + ", ".join(sorted(missing)))
    require(not extra, "Unknown input fields (use extensions for data): " + ", ".join(sorted(extra)))
    check_tree(c)
    require(type(c["schema"]) is int and c["schema"] == 1, "Unsupported character schema")
    for key in ("name", "class", "client", "mechanics"):
        label(c[key], key)
    for key in (SECTIONS - {"paragon"}) | ({"conditions", "extensions", "gear_overrides",
                                            "glyphs", "attachments"} & c.keys()):
        mapping(c[key], key)
    for key in ("skill_budget", "point_budget", "paragon_limit"):
        if key in c:
            rank(c[key], key)
    for key in ("difficulty", "environment"):
        if key in c and c[key] is not None:
            require(type(c[key]) in (dict, int, str), f"Invalid {key}")
    for v in c.get("gear_overrides", {}).values():
        number(v, "gear override")
    for v in c.get("glyphs", {}).values():
        if v is not None:
            mapping(v, "glyph")
    for v in c["base"].values():
        number(v, "base")
    for v in c["assignments"].values():
        if v is not None:
            label(v, "equipment reference")
    for key in ("weapon", "technique"):
        if c["class_config"].get(key) is not None:
            label(c["class_config"][key], key)
    if c.get("profile") is not None:
        # Profile inputs are data only. References can point to an absent
        # inventory, and profile-specific nodes need not use the demo shape.
        if type(c["profile"]) is not int:
            label(c["profile"], "profile")
        require(isinstance(c["paragon"], (dict, list)), "Invalid profile Paragon data")
        for obj in c["equipment"].values():
            mapping(obj, "profile item")
        for v in c["skills"].values():
            if isinstance(v, dict):
                rank(v.get("rank"), "skill")
                mapping(v.get("mods", {}), "skill modifiers")
            else:
                rank(v, "skill")
        return
    mapping(c["paragon"], "paragon")
    for v in c["scenario"].values():
        require(v is None or type(v) is bool, "Use true, false or null for conditions")
    for v in c["skills"].values():
        rank(v, "skill")
    for item in c["equipment"].values():
        effect(item, True)
    for node in c["paragon"].values():
        effect(node, False)
    list(equipped(c))


def reference(source):
    require(isinstance(source, dict) and set(source) == {"id", "revision"},
            "Expected source id and revision only")
    label(source["id"], "source id")
    require(type(source["revision"]) is int and 0 < source["revision"] < 2**53,
            "Invalid source revision")
    return source


def export_saved(record):
    config = {k: v for k, v in record.items() if k not in LOCAL}
    source = reference(dict(id=record["id"], revision=record["revision"]))
    document = dict(format=FORMAT, version=1, source=source, configuration=config)
    if "imported_from" in record:
        document["origin"] = reference(record.get("import_origin", record["imported_from"]))
    validate(config)
    return encode_document(document)


def encode_document(document):
    raw = dumps(document).encode("utf8")
    require(len(raw) <= MAX_BYTES, "Configuration exceeds 256 KiB")
    return raw


def read_document(raw):
    require(0 < len(raw) <= MAX_BYTES, "Choose a JSON file up to 256 KiB")
    try:
        doc = mapping(loads(raw.decode("utf8")), "Document")
    except RecursionError:
        raise ValueError("Configuration too deeply nested") from None
    require(doc.get("format") == FORMAT, "Not a Character Builder configuration")
    require(type(doc.get("version")) is int and doc["version"] == 1,
            "Unsupported configuration version (expected 1)")
    require(set(doc) - {"origin"} == {"format", "version", "source", "configuration"},
            "Expected format, version, source and configuration only (optional origin)")
    source = reference(doc["source"])
    origin = reference(doc.get("origin", source))
    config = doc["configuration"]
    # Future re-export adds a local UUID and an origin. Bound the canonical
    # representation too, even when a compact UTF-8 input expands on encoding.
    validate(config)
    encode_document(dict(doc, source={"id": "0" * 32, "revision": 1}, origin=origin))
    return dict(config, id="", revision=0, imported_from=source, import_origin=origin)
