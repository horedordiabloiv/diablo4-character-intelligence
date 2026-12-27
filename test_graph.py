from builder_server_v11 import calculate, definitions, ROOT, compare
import unittest, json


class GraphTests(unittest.TestCase):
    def setUp(self):
        self.c = json.loads((ROOT/'characters.json').read_text())[0]

    def evaluate(self):
        return calculate(self.c, definitions())

    def test_eligibility(self):
        for state in (False, None):
            self.c['equipment']['c']['when'] = 'use'
            self.c['scenario']['use'] = state
            self.assertIsNone(self.evaluate()['results']['Card midpoint']['value'])
        self.c['scenario']['use'] = False
        self.c['equipment']['a'].update(when='use', stats={'Strength':None})
        self.assertEqual(self.evaluate()['results']['Strength']['value'], '12.0000')
        self.c['equipment']['a']['when'] = ''
        with self.assertRaises(ValueError):
            self.evaluate()

    def test_trace(self):
        initial = self.evaluate()
        self.assertEqual(initial['reverse']['Whirlwind rank'][0]['rule'], 'Whirlwind coefficient')
        self.c['assignments']['Hands'] = None
        delta = compare(initial,self.evaluate())
        self.assertEqual(delta['Whirlwind rank']['removed'], ['grant/a/Whirlwind'])
        self.assertEqual(delta['Whirlwind card illustration']['delta'], '-4.2000')
        self.c['skills']['Whirlwind'] = 2
        self.assertIsNone(self.evaluate()['results']['Whirlwind coefficient']['value'])
        self.c['equipment']['b']['grants']['invented'] = 1
        self.assertIn('Unsupported grant', str(self.evaluate()['unsupported']))
        self.c['assignments']['invented'] = 'a'
        self.c['equipment']['a']['slot'] = 'invented'
        with self.assertRaises(ValueError):
            self.evaluate()
