"""Portable source inputs. No code, saved lineage or installed capabilities."""

import re
from decimal import Decimal, InvalidOperation

from builder_v11 import equipped
from exact_json import dumps, loads, ordered_range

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
    "calculated_totals", "calculated", "computed_totals", "calculated_outputs",
    "observed", "observation_overrides", "observed_overrides", "measurement_authority",
    "auth", "auth_token", "refresh_token", "bearer_token", "client_secret",
    "access_key", "secret_key", "credential", "local_secret", "local_secrets",
    "authorization_header", "runtime_authority", "api_secret", "enable_extensions",
    "observation_override", "measurement_override", "measurement_enabled",
    "calculation_overrides", "calculated_values", "derived_outputs", "runtime_permissions",
}


def normalized(key):
    return re.sub("[^a-z0-9]", "", key.casefold())


RESTRICTED = {normalized(key) for key in RESERVED}


def portable_data(value):
    # Only project trusted local records. Imported data must pass unchanged
    # through the schema checks instead of silently losing fields.
    if isinstance(value, dict):
        return {k: portable_data(v) for k, v in value.items()
                if normalized(k) not in RESTRICTED}
    if isinstance(value, list):
        return [portable_data(v) for v in value]
    return value


def fields(obj, allowed, field):
    extra = mapping(obj, field).keys() - allowed
    require(not extra, f"Unknown {field} fields: " + ", ".join(sorted(extra)))
    if "extensions" in obj:
        mapping(obj["extensions"], "extensions")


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
            require(normalized(key) not in RESTRICTED, "Reserved local or unsafe field: " + key)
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


def array(value, field):
    require(isinstance(value, list), f"{field} must be an array")
    return value


def effect(obj, item, profile):
    allowed = {"stats", "lines", "grants", "when", "extensions"}
    if item:
        allowed.update({"id", "name", "slot", "unique", "range"})
        if profile:
            allowed.update({"affixes", "weapon_card", "ranks", "set_name", "charm_capacity"})
    fields(obj, allowed, "item" if item else "Paragon node")
    if item:
        label(obj.get("slot"), "item slot")
        for key in ("id", "name", "unique", "set_name"):
            if obj.get(key) is not None:
                label(obj[key], key)
        if obj.get("range") is not None:
            require(ordered_range(obj["range"]), "Invalid item range")
        for affix in array(obj.get("affixes", []), "affixes"):
            fields(affix, {"stat", "unit", "value"}, "affix")
            for k in ("stat", "unit"):
                label(affix.get(k), k)
            number(affix.get("value"), "affix")
        if "weapon_card" in obj:
            card = obj["weapon_card"]
            fields(card, {"low", "high", "aps"}, "weapon card")
            for v in card.values():
                number(v, "weapon card")
            if card.get("low") is not None and card.get("high") is not None:
                require(ordered_range([card["low"], card["high"]]), "Invalid weapon card range")
        rank(obj.get("charm_capacity"), "charm capacity")
    if "when" in obj:
        label(obj["when"], "condition")
    stats = mapping(obj.get("stats", {} if profile else None), "stats")
    for v in stats.values():
        number(v, "stats")
    for key, v in mapping(obj.get("lines", {}), "lines").items():
        require(key not in stats and isinstance(v, str), "Expected one text line per stat")
    for key in ("grants", "ranks"):
        for v in mapping(obj.get(key, {}), key).values():
            rank(v, "grant")


def validate_boards(c):
    for glyph in c.get("glyphs", {}).values():
        if glyph is not None:
            fields(glyph, {"glyph", "radius", "level_index", "extensions"}, "glyph")
            label(glyph.get("glyph"), "glyph")
            for key in ("radius", "level_index"):
                rank(glyph.get(key), key)
    boards = c.get("attachments", {})
    fields(boards, {"order", "links", "rotations", "extensions"}, "attachments")
    for board in array(boards.get("order", []), "board order"):
        label(board, "board")
    for link in array(boards.get("links", []), "board links"):
        require(len(array(link, "link")) == 2, "Expected two link endpoints")
        for endpoint in link:
            label(endpoint, "link endpoint")
    for value in mapping(boards.get("rotations", {}), "rotations").values():
        require(type(value) is int and 0 <= value <= 3, "Invalid board rotation")


def validate_allocations(c, profile):
    for value in c["skills"].values():
        if profile and isinstance(value, dict):
            fields(value, {"rank", "legacy_modifiers", "mods", "extensions"}, "skill")
            rank(value.get("rank"), "skill")
            rank(value.get("legacy_modifiers"), "legacy modifiers")
            for v in mapping(value.get("mods", {}), "skill modifiers").values():
                rank(v, "skill modifier")
        else:
            rank(value, "skill")
    if profile and isinstance(c["paragon"], list):
        for ref in c["paragon"]:
            label(ref, "Paragon reference")
    else:
        for node in mapping(c["paragon"], "paragon").values():
            effect(node, False, profile)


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
    validate_boards(c)
    for v in c["base"].values():
        number(v, "base")
    for v in c["assignments"].values():
        if v is not None:
            label(v, "equipment reference")
    for key in ("weapon", "technique"):
        if c["class_config"].get(key) is not None:
            label(c["class_config"][key], key)
    if "extensions" in c["class_config"]:
        mapping(c["class_config"]["extensions"], "class extensions")
    rank(c["class_config"].get("expertise_rank"), "expertise rank")
    profile = c.get("profile") is not None
    if profile and type(c["profile"]) is not int:
        label(c["profile"], "profile")
    for v in c["scenario"].values():
        if profile:
            require(not isinstance(v, (dict, list)), "Profile scenario values must be scalar")
        else:
            require(v is None or type(v) is bool, "Use true, false or null for conditions")
    for v in c.get("conditions", {}).values():
        require(not isinstance(v, (dict, list)), "Conditions must be scalar")
    validate_allocations(c, profile)
    for item in c["equipment"].values():
        effect(item, True, profile)
    # Profile assignments can reference a separate, unavailable inventory.
    if not profile:
        list(equipped(c))


def reference(source):
    require(isinstance(source, dict) and set(source) == {"id", "revision"},
            "Expected source id and revision only")
    label(source["id"], "source id")
    require(type(source["revision"]) is int and 0 < source["revision"] < 2**53,
            "Invalid source revision")
    return source


def export_saved(record):
    config = portable_data({k: v for k, v in record.items() if k not in LOCAL})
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
    validate(config)
    return dict(config, id="", revision=0, imported_from=source, import_origin=origin)
