from builder_server_v11 import calculate, definitions, ROOT, compare
import unittest, json


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.c = json.loads((ROOT / "characters.json").read_text())[0]

    def evaluate(self):
        return calculate(self.c, definitions())

    def test_eligibility(self):
        for state in (False, None):
            self.c["equipment"]["c"]["when"] = "use"
            self.c["scenario"]["use"] = state
            self.assertIsNone(self.evaluate()["results"]["Card midpoint"]["value"])
        self.c["scenario"]["use"] = False
        self.c["equipment"]["a"].update(when="use", stats={"Strength": None})
        self.assertEqual(self.evaluate()["results"]["Strength"]["value"], "12.0000")
        self.c["equipment"]["a"]["when"] = ""
        with self.assertRaises(ValueError):
            self.evaluate()

    def test_trace(self):
        initial = self.evaluate()
        self.assertEqual(
            initial["reverse"]["Whirlwind rank"][0]["rule"], "Whirlwind coefficient"
        )
        self.c["assignments"]["Hands"] = None
        delta = compare(initial, self.evaluate())
        self.assertEqual(delta["Whirlwind rank"]["removed"], ["grant/a/Whirlwind"])
        self.assertEqual(delta["Whirlwind card illustration"]["delta"], "-4.2000")
        self.c["skills"]["Whirlwind"] = 2
        self.assertIsNone(self.evaluate()["results"]["Whirlwind coefficient"]["value"])
        self.c["equipment"]["b"]["grants"]["invented"] = 1
        self.assertIn("Unsupported grant", str(self.evaluate()["unsupported"]))
        self.c["assignments"]["invented"] = "a"
        self.c["equipment"]["a"]["slot"] = "invented"
        with self.assertRaises(ValueError):
            self.evaluate()

    def test_other_grant_and_missing_table(self):
        self.c["paragon"]["node1"]["grants"] = {"Whirlwind": 1}
        data = definitions()
        del data["classes"]["Barbarian"]["skills"]["Whirlwind"]["table"]
        result = calculate(self.c, data)
        self.assertEqual(result["results"]["Whirlwind rank"]["value"], "22")
        self.assertIn("grant/node/node1/Whirlwind", result["reverse"])
        self.assertIn(
            "missing coefficient",
            str(result["results"]["Whirlwind coefficient"]["holds"]),
        )
        self.assertIsNone(result["results"]["Whirlwind card illustration"]["value"])

    def test_invalid_conditions_and_budget(self):
        self.c.update(skill_budget=14)
        with self.assertRaises(ValueError):
            self.evaluate()
        self.c["skill_budget"] = 15
        for invalid in (0, False, None, "  "):
            self.c["equipment"]["c"]["when"] = invalid
            with self.assertRaises(ValueError):
                self.evaluate()

    def test_receipt_ownership(self):
        from copy import deepcopy

        self.c.update(
            parent=["a", 1],
            previous=["b", 2],
            conditions={"flag": False},
            environment={"area": ["demo"]},
            difficulty={"level": 1},
        )
        data = definitions()
        data["source"] = {"references": ["illustrative"]}
        before = calculate(self.c, data)
        snapshot = deepcopy(before)
        self.c["conditions"]["flag"] = True
        with self.assertRaises(ValueError):
            compare(before, calculate(self.c, data))
        self.c["scenario"].clear()
        self.c["parent"].clear()
        self.c["previous"].clear()
        self.c["environment"]["area"].append("other")
        self.c["difficulty"]["level"] = 2
        data["source"]["references"].clear()
        self.assertEqual(before, snapshot)

    def test_release_bound_to_receipt(self):
        data = definitions()
        data["release"] = "example-a"
        first = calculate(self.c, data)
        data["release"] = "example-b"
        second = calculate(self.c, data)
        self.assertEqual(first["metadata"]["mechanics_release"], "example-a")
        self.assertNotEqual(
            first["metadata"]["data_digest"], second["metadata"]["data_digest"]
        )
        with self.assertRaises(ValueError):
            compare(first, second)
