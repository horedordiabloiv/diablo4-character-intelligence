"""Portable configuration contract, with synthetic inputs and disposable stores."""

from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from builder_server_v11 import Application
from builder_v11 import compare, definitions
import configuration
import exact_json


def selection(row):
    return {"id": row["id"], "revision": row["revision"]}


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.source = Application(self.folder / "source")
        self.app = Application(self.folder / "target")
        self.training, self.other = self.source.store.history()
        self.raw = self.source.export(selection(self.training))
        self.doc = json.loads(self.raw)

    def load(self, **fields):
        self.doc["configuration"].update(fields)
        return self.app.import_file(exact_json.dumps(self.doc).encode())

    def test_saved_revision_only(self):
        saved = self.source.save(self.training, "copy")
        saved["name"] = "Unsaved draft"
        old = self.source.export(selection(saved))
        later = self.source.save(saved, "save")
        self.assertEqual(self.source.export(selection(saved)), old)
        self.assertNotEqual(old, self.source.export(selection(later)))
        self.assertEqual(json.loads(old)["configuration"]["name"], "Training build")
        for invalid in [saved, dict(id="example", revision=True), dict(id="missing", revision=1)]:
            with self.assertRaises(ValueError):
                self.source.export(invalid)

    def test_training_and_restart(self):
        before = self.source.calculate(self.training)
        imported = self.app.import_file(self.raw)
        initial = self.app.calculate(imported)
        self.assertEqual(initial["results"], before["results"])
        self.assertEqual(initial["results"]["Whirlwind rank"]["value"], "21")
        exported = json.loads(self.app.export(selection(imported)))
        self.assertEqual(exported["configuration"], self.doc["configuration"])
        self.assertEqual(exported["origin"], selection(self.training))
        imported["assignments"]["Hands"] = None
        after = self.app.calculate(imported)
        change = compare(initial, after)["Whirlwind rank"]
        self.assertEqual((change["after"], change["delta"]), ("18", "-3"))
        self.assertEqual(change["removed"], ["grant/a/Whirlwind"])
        self.assertEqual(after["results"]["Whirlwind coefficient"]["value"], "1.8000")
        copy = self.app.save(imported, "copy")
        self.assertEqual(copy["parent"], [imported["id"], 1])
        next_row = self.app.save(imported, "save")
        self.assertEqual(next_row["previous"], [imported["id"], 1])
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.app.save(imported, "save")
        other = Application(self.folder / "target")
        self.assertEqual(other.calculate(other.saved(imported["id"], 1)), initial)
        self.assertEqual(other.calculate(other.saved(imported["id"], 2))["results"], after["results"])
        self.assertEqual(other.store.history()[:2], self.source.store.history())
        self.assertFalse(self.source.store.path.exists())

    def test_new_unsupported_class(self):
        draft = dict(self.other, id="", revision=0, name="Manual")
        draft["base"]["Armor"] = None
        draft["scenario"] = {"eligible": None}
        saved = self.source.save(draft, "new")
        row = self.app.import_file(self.source.export(selection(saved)))
        result = self.app.calculate(row)
        self.assertIn("Class mechanics unsupported for Example", result["unsupported"])
        self.assertEqual(result["results"]["Critical chance"]["value"], "0.0000")
        self.assertIsNone(result["results"]["Partial Armor"]["value"])
        row["base"]["Armor"] = 1
        revision = self.app.save(row, "save")
        self.assertEqual(self.app.calculate(revision)["results"]["Partial Armor"]["value"], "9.0000")

    def test_precision_conditions_and_unknowns(self):
        number = Decimal("0.123456789012345678901234567890")
        row = self.load(
            base={"Strength": number, "Armor": "0.0000", "Critical chance": None},
            scenario={"eligible": None}, conditions={"rain": False},
            environment={"area": ["test"]}, difficulty={"level": 1},
            class_config={"weapon": None, "custom": [False, 0, None, number]},
            extensions={"example": {"large": 9007199254740993, "value": number}},
        )
        self.assertIsNone(self.app.calculate(row)["results"]["Strength"]["value"])
        again = self.app.import_file(self.app.export(selection(row)))
        self.assertEqual(again["imported_from"], selection(row))
        self.assertEqual(again["import_origin"], selection(self.training))
        for key, value in self.doc["configuration"].items():
            self.assertEqual(again[key], value)
        self.assertEqual(again["extensions"]["example"]["value"], number)

    def test_missing_pack_and_client_mismatch(self):
        for key in ("mechanics", "client"):
            self.doc = json.loads(self.raw)
            row = self.load(**{key: "future"})
            with self.assertRaisesRegex(ValueError, "held"):
                self.app.calculate(row)
            row["class_config"]["unresolved"] = None
            saved = self.app.save(row, "save")
            fetched = self.app.saved(saved["id"], 2)
            self.assertEqual(fetched, saved)
            self.assertEqual(self.app.save(fetched, "copy")[key], "future")
            with self.assertRaisesRegex(ValueError, "versions"):
                self.app.save(dict(saved, **{key: self.training[key]}), "save")

    def test_profile_does_not_authorize_extension(self):
        pack = dict(definitions(), revision="test-pack")
        def forbidden():
            self.fail("Imported data invoked extension")
        self.app.install(pack, {"Barbarian": forbidden}, {})
        row = self.load(mechanics="test-pack")
        self.assertEqual(self.app.calculate(row)["results"]["Strength"]["value"], "15.0000")
        advanced = self.load(profile="sample", skills={"whirl": {"rank": 2}},
                             paragon=["node"], glyphs={"board": None},
                             gear_overrides={"line": 0}, attachments={"links": []})
        with self.assertRaisesRegex(ValueError, "profile"):
            self.app.calculate(advanced)
        saved = self.app.save(advanced, "save")
        self.assertEqual(json.loads(self.app.export(selection(saved)))["configuration"],
                         self.doc["configuration"])
        with self.assertRaises(ValueError):
            self.app.save(dict(advanced, profile=None), "copy")

    def test_identity_and_immutable_local_history(self):
        self.app.store.seeds[0]["locked"] = True
        first, second = self.load(), self.load()
        self.assertEqual(len({first["id"], second["id"], self.training["id"]}), 3)
        for row in (first, second):
            self.assertEqual(row["revision"], 1)
            self.assertEqual(row["imported_from"], selection(self.training))
            self.assertFalse({"parent", "previous", "locked"} & row.keys())
        with self.assertRaisesRegex(ValueError, "immutable"):
            self.app.save(self.training, "save")
        with self.assertRaises(ValueError):
            self.app.save(dict(first, imported_from=selection(second)), "save")
        self.assertTrue(self.app.saved("example", 1)["locked"])

    def test_generated_id_collision(self):
        from uuid import UUID
        taken, free = UUID(int=1), UUID(int=2)
        self.app.store.seeds.append(dict(self.training, id=taken.hex))
        with patch("manager.uuid4", side_effect=[taken, free]):
            self.assertEqual(self.load()["id"], free.hex)
        self.assertEqual(self.app.saved(taken.hex, 1)["name"], "Training build")

    def test_export_excludes_local_state(self):
        row = dict(self.training, locked=True, parent=["previous", 1],
                   results={"output": 111}, receipt={}, observations={}, measurements=True,
                   credentials="excluded", inventory_digest="local")
        self.assertEqual(configuration.export_saved(row), self.raw)
        with self.assertRaises(ValueError):
            configuration.export_saved(dict(row, unrecognized="unknown"))

    def reject_all(self, cases):
        self.app.import_file(self.raw)
        before = self.app.store.path.read_bytes()
        for i, raw in enumerate(cases):
            with self.subTest(case=i):
                with self.assertRaises(ValueError):
                    self.app.import_file(raw)
                self.assertEqual(self.app.store.path.read_bytes(), before)

    def test_bad_json_and_limits(self):
        cases = [
            b"{", b"null", b"\xff", b"{}", b" " * (configuration.MAX_BYTES + 1),
            b"[" * 2000 + b"]" * 2000,
            self.raw.replace(b'"Strength": 10', b'"Strength": 10, "Strength": 11'),
        ]
        for literal in (b"NaN", b"Infinity", b"-Infinity", b"1e9000", b"true", b'"NaN"'):
            cases.append(self.raw.replace(b'"Strength": 10', b'"Strength": ' + literal))
        self.reject_all(cases)

    def test_invalid_shapes_authority_and_versions(self):
        cases = []
        for change in ({"format": "unknown"}, {"version": True}, {"version": 2},
                       {"source": {"id": "example", "revision": 1, "locked": True}},
                       {"configuration": []}, {"parent": ["example", 1]}):
            cases.append(json.dumps(dict(self.doc, **change)).encode())
        for key, value in [
            ("schema", False), ("class", []), ("client", None), ("base", []),
            ("scenario", {"flag": 0}), ("assignments", {"Hands": "b"}),
            ("equipment", {"x": {"stats": []}}), ("skills", {"Whirlwind": True}),
            ("paragon", {"x": {"stats": {}, "when": False}}), ("class_config", None),
            ("name", "  "), ("name", "line\nbreak"), ("skills", {"Whirlwind": 999}),
            ("extensions", {"deep": json.loads("[" * 35 + "]" * 35)}),
            ("extensions", {"large": [0] * 10001}), ("extensions", {"__proto__": {}}),
            ("class_config", {"measurements": True}), ("mechanics", []),
            ("extensions", {"password": "not an input"}),
        ] + [(k, True) for k in configuration.LOCAL]:
            doc = deepcopy(self.doc)
            doc["configuration"][key] = value
            cases.append(json.dumps(doc).encode())
        self.reject_all(cases)

    def test_markup_is_plain_data(self):
        text = '<img src=x onerror="window.executed=true">'
        saved = self.load(name=text, extensions={"unknown": text})
        self.assertEqual(self.app.saved(saved["id"], 1)["name"], text)
        self.assertEqual(json.loads(self.app.export(selection(saved)))["configuration"]["name"], text)


class PortableRegressionTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app = Application(folder.name)
        self.path = self.app.store.path
        self.raw = self.app.export(dict(id="example", revision=1))
        self.doc = json.loads(self.raw)
        self.config = self.doc["configuration"]
        self.original = self.app.import_file(self.raw)

    def import_current(self):
        return self.app.import_file(exact_json.dumps(self.doc).encode())

    def reject(self, operation, reason):
        before = self.path.read_bytes()
        with self.assertRaisesRegex(ValueError, reason):
            operation()
        self.assertEqual(self.path.read_bytes(), before)

    def test_exact_ranges_on_import_draft_and_restart(self):
        for pair, midpoint in [
            ("[0.1,0.100000000000000001]", "0.1000"),
            ("[0.099999999999999999,0.1]", "0.1000"),
            ("[0.1,0.1]", "0.1000"),
            ("[0.15,0.25]", "0.2000"),
        ]:
            with self.subTest(pair=pair):
                item = self.config["equipment"]["c"]
                item["range"] = exact_json.loads(pair)
                imported = self.import_current()
                edited = self.app.save(imported, "save")
                reopened = Application(self.path.parent)
                row = reopened.saved(edited["id"], 2)
                self.assertEqual(reopened.calculate(row)["results"]["Card midpoint"]["value"], midpoint)
                doc = exact_json.loads(reopened.export(selection(row)).decode())
                self.assertEqual(doc["configuration"]["equipment"]["c"], item)
                if item["range"][0] != item["range"][1]:
                    item["range"].reverse()
                    self.reject(self.import_current, "range")
                    row["equipment"]["c"] = item
                    self.reject(lambda: reopened.calculate(row), "range")
                    self.reject(lambda: reopened.save(row, "save"), "range")
                    self.reject(lambda: reopened.save(row, "copy"), "range")

    def test_unresolved_inventory_across_pack_installation(self):
        self.config.update(mechanics="extra")
        self.config["class"] = "Unregistered"
        spare = {"slot": "Future", "stats": {}}
        self.config["equipment"]["spare"] = spare
        first = self.import_current()
        revision = self.app.save(dict(first, name="Later"), "save")
        self.app = Application(self.path.parent)
        data = dict(definitions(), revision="extra")
        self.app.install(data, {}, {})
        for row in [self.app.saved(revision["id"], 2), self.import_current()]:
            result = self.app.calculate(row)
            self.assertIn("Future", str(result["unsupported"]))
            self.assertEqual(result["results"]["Strength"]["value"], "15.0000")
            saved = self.app.save(dict(row, name="Installed"), "save")
            copy = self.app.save(saved, "copy")
            reopened = Application(self.path.parent)
            doc = json.loads(reopened.export(selection(copy)))
            self.assertEqual(doc["configuration"]["equipment"]["spare"], spare)
        self.config["assignments"]["Future"] = "spare"
        held = self.import_current()
        with self.assertRaisesRegex(ValueError, "Equipped slot unavailable"):
            self.app.calculate(held)
        held["assignments"]["Future"] = None
        self.assertEqual(self.app.calculate(self.app.save(held, "save"))["results"],
                         result["results"])
        self.config["assignments"]["Future"] = "a"
        self.reject(self.import_current, "Incompatible assignment")
        data["slots"].append("Future")
        self.reject(lambda: self.app.save(copy, "save"), "Installed mechanics changed")

    def test_local_fields_are_excluded_and_untrusted_fields_rejected(self):
        record = deepcopy(self.original)
        payload = {"unresolved": [0, None, {"tag": "example"}]}
        local = {"apiKey": "dummy", "accessToken": "dummy", "privateKey": "dummy",
                 "nested": [{"api_key": "dummy", "api-key": "dummy"}]}
        record["extensions"] = dict(payload, **local)
        record["equipment"]["a"]["calculated_totals"] = {"Strength": 999}
        clean = configuration.export_saved(record)
        self.assertNotIn(b"dummy", clean)
        self.assertNotIn(b"calculated_totals", clean)
        saved = self.app.import_file(clean)
        self.assertEqual(saved["extensions"]["unresolved"], payload["unresolved"])
        self.assertEqual(self.app.calculate(saved)["results"]["Strength"]["value"], "15.0000")
        self.assertNotIn(b"dummy", self.app.export(selection(saved)))
        for key in [*local, "Private-Key", "observationOverrides", "calculatedTotals"]:
            with self.subTest(key=key):
                self.config["extensions"] = {key: local.get(key, "dummy")}
                self.reject(self.import_current, "Reserved")
                self.reject(lambda: self.app.save(dict(saved, extensions=self.config["extensions"]),
                                                  "copy"), "Reserved")
        del self.config["extensions"]
        for key in ("calculated_totals", "unrecognized"):
            self.config["equipment"]["a"][key] = {}
            self.reject(self.import_current, "Reserved|Unknown item")
            del self.config["equipment"]["a"][key]

    def test_profile_data_round_trip_without_local_authority(self):
        value = Decimal("0.100000000000000001")
        self.config.update(
            profile=11, skills={"sample": {"rank": 1, "mods": {"branch": 0}}},
            attachments={"order": ["board"], "rotations": {"board": 0}, "links": []},
            glyphs={"board": {"glyph": "sample", "radius": 1, "level_index": None}},
            paragon=["board:node"], scenario={"rate": value, "branch": None},
            extensions={"counter": 9007199254740993, "values": [None, False, value]},
        )
        self.config["equipment"]["spare"] = {
            "slot": "Other", "affixes": [{"stat": "sample", "unit": "points", "value": value}],
            "weapon_card": {"low": 0.1, "high": value, "aps": 1},
        }
        row = self.import_current()
        copied = self.app.save(dict(row, name="Updated"), "copy")
        saved = self.app.save(copied, "save")
        with self.assertRaisesRegex(ValueError, "trusted local binding"):
            self.app.calculate(saved)
        reopened = Application(self.path.parent)
        exported = exact_json.loads(reopened.export(selection(saved)).decode())
        self.assertEqual(exported["configuration"], dict(self.config, name="Updated"))

    def test_validate_profile_before_holds(self):
        malformed = [
            {"equipment": {"a": {"slot": "Hands", "stats": False}}},
            {"equipment": {"a": {"slot": False, "stats": {}}}},
            {"scenario": {"flag": []}},
            {"paragon": [None, False, 3]},
            {"skills": {"skill": {"mods": {"bonus": True}}}},
            {"attachments": {"links": [["a"]]}},
            {"glyphs": {"board": {"glyph": "test", "radius": False}}},
        ]
        for pack in ("demo-1", "missing"):
            self.config.update(mechanics=pack, profile=11)
            saved = self.import_current()
            for bad in [*malformed, {k: v for row in malformed for k, v in row.items()}]:
                with self.subTest(pack=pack, fields=list(bad)):
                    doc = dict(self.doc, configuration=dict(self.config, **bad))
                    self.reject(lambda: self.app.import_file(json.dumps(doc).encode()), ".")
                    self.reject(lambda: self.app.save(dict(saved, **bad), "save"), ".")

    def test_final_envelope_limit_at_revision_transition(self):
        limit = configuration.MAX_BYTES
        extension = {str(i): "x" * 16000 for i in range(16)}
        extension["label"] = "é"
        trial = dict(self.original, extensions=extension)
        extension["label"] += "y" * (limit - len(configuration.export_saved(trial)))
        self.config["extensions"] = extension
        row = self.import_current()
        for revision in range(1, 10):
            if revision > 1:
                row = self.app.save(row, "save")
            self.assertEqual(len(self.app.export(selection(row))), limit)
        self.reject(lambda: self.app.save(row, "save"), "256 KiB")
        copied = self.app.save(row, "copy")
        self.assertEqual(copied["parent"], [row["id"], 9])
        row["extensions"]["label"] += "z"
        self.reject(lambda: self.app.save(row, "copy"), "256 KiB")
        row["extensions"]["label"] = row["extensions"]["label"][:-2]
        shorter = self.app.save(row, "copy")
        current = self.app.save(row, "save")
        self.assertEqual(current["revision"], 10)
        reopened = Application(self.path.parent)
        for saved in reopened.store.history():
            size = len(reopened.export(selection(saved)))
            self.assertLessEqual(size, limit)
            if saved["id"] == shorter["id"]:
                self.assertEqual(size, limit - 1)
            if saved["id"] in {row["id"], copied["id"]}:
                self.assertEqual(size, limit)
