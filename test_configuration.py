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
