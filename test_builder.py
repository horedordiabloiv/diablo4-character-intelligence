import json
import tempfile
import unittest
from builder_v11 import ROOT, definitions, evaluate, compare
from manager import Store


class TestBuild(unittest.TestCase):
    def setUp(self):
        self.a, self.b = json.loads((ROOT/'characters.json').read_text())
        self.data = definitions()

    def calc(self, c):
        return evaluate(c, c['scenario'], self.data)

    def test_versions(self):
        original = self.calc(self.a)
        self.assertEqual(original['results']['Partial Armor']['value'], '57.0000')
        self.data['armor_per_strength'] = '3'
        self.assertEqual(self.calc(self.a)['results']['Partial Armor']['value'], '72.0000')
        del self.data['armor_per_strength']
        out = self.calc(self.a)['results']
        self.assertIsNone(out['Partial Armor']['value'])
        self.assertEqual(out['Strength']['value'], '15.0000')
        self.data['reference'] = 'foreign'
        with self.assertRaises(ValueError):
            self.calc(self.a)
        with self.assertRaises(ValueError):
            definitions(ROOT/'characters.json')

    def test_conditions(self):
        self.a['scenario'] = {}
        self.assertIsNone(self.calc(self.a)['results']['Strength']['value'])
        self.a['scenario']['eligible'] = False
        out = self.calc(self.a)
        self.assertEqual(out['results']['Strength']['value'], '13.0000')
        self.assertEqual(out['forward']['Strength'][-1]['status'], 'inactive')
        self.assertEqual(out['results']['Critical chance']['value'], '0.0000')
        with self.assertRaises(ValueError):
            compare(out, self.calc(self.b))

    def test_history(self):
        with tempfile.TemporaryDirectory() as d:
            store = Store(d, [self.b])
            variant = store.save(self.b, 'copy')
            variant['base']['Strength'] = 8
            store.save(variant, 'save')
            with self.assertRaises(ValueError):
                store.save(variant, 'save')
            rows = Store(d, [self.b]).history()
            self.assertEqual([r['base']['Strength'] for r in rows], [4,4,8])
            self.assertEqual(rows[-1]['parent'], ['other',1])

    def test_plugin(self):
        from builder_server_v11 import calculate
        original = calculate(self.a, self.data)
        self.assertTrue(calculate(self.b, self.data)['unsupported'])
        self.assertEqual(original, calculate(self.a, self.data))
        self.a['assignments']['Hands'] = None
        result = calculate(self.a, self.data)
        self.assertEqual(compare(original, result)['Whirlwind rank']['delta'], '-3')
        self.assertEqual(result['results']['Whirlwind coefficient']['value'], '1.8000')
        self.assertNotIn('grant/a/Whirlwind', result['sources'])
        self.a['assignments']['Hands'] = 'b'
        with self.assertRaises(ValueError):
            calculate(self.a, self.data)
