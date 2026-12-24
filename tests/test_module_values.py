from hashlib import sha256
from unittest import TestCase

from examples.module_changes import rows
from quality_engine.dependencies import analyze,candidate_impact,changes,impact


class ModuleValues(TestCase):
    def test_reference_and_ablations(self):
        data = list(rows())
        self.assertEqual(len(data),24*4)
        self.assertEqual([sum(r['tp'] for r in data if r['strategy']==k)
                          for k in ('body','module','all','bindings')],[0,0,48,48])
        self.assertEqual([sum(r['fp'] for r in data if r['strategy']==k)
                          for k in ('body','module','all','bindings')],[0,24,72,0])

    def test_two_sides_with_dictionary_and_event(self):
        source = "LIMIT = {'edge': 4}\ndef price(): return LIMIT['edge']\ndef order(): return price()"
        after = source.replace('4','5')
        event = dict(function='fee.order',reads=[],writes=['output:cost'])
        result = candidate_impact({'fee':source},[event],sha256(source.encode()).hexdigest(),after.encode())
        self.assertEqual(result['modified'],[])
        self.assertEqual(result['bindings'],['global:fee.LIMIT'])
        self.assertEqual(result['current']['affected'],['fee.order','fee.price','global:fee.LIMIT'])
        self.assertIn('output:cost',result['previous']['affected'])
        self.assertFalse(result['observed_after'])
        self.assertEqual(result['status'],'PARTIAL')
        with self.assertRaises(ValueError):
            analyze({'fee':source},[dict(event,function='global:fee.LIMIT')])

    def test_defaults_and_closure(self):
        source = """RATE = 4
def default(RATE=RATE): return RATE
def scale(*RATE): return RATE
def peek(**RATE): return RATE
def outer(RATE):
    def enclosed(): return RATE
    return enclosed()
def direct():
    def nested(): return RATE
    return nested()
"""
        g = analyze({'m':source})
        self.assertEqual(impact(g,['global:m.RATE'])['affected'],
                         ['global:m.RATE','m.default','m.direct','m.direct.nested'])
        self.assertEqual(changes({'m':source},{'m':source+' # doc'})['bindings'],[])

    def test_added_and_removed(self):
        old = {'m':'BASE = 4\ndef total(): return BASE'}
        new = {'m':'OTHER = 9\ndef total(): return OTHER'}
        result = changes(old,new)
        self.assertEqual(result['bindings'],['global:m.BASE','global:m.OTHER'])
        self.assertEqual(result['previous']['affected'],['global:m.BASE','m.total'])
        self.assertEqual(result['current']['affected'],['global:m.OTHER','m.total'])

    def test_ambiguous_is_partial(self):
        for statements in ('X = 2\nX = 3','X = 2\nX += 1','X = 2\nif other: X = 4',
                           'X = 2\nfrom unknown import *','X = 2\ndef set_x():\n global X\n X=8'):
            g = analyze({'m':statements+'\ndef get(): return X'})
            self.assertEqual(g['status'],'PARTIAL')
            self.assertNotIn('global:m.X',g['bindings'])
        g = analyze({'p':'X=1','q':'from p import X\nX=4\ndef read(): return X'})
        self.assertEqual(impact(g,['global:p.X'])['affected'],['global:p.X'])
        self.assertEqual(g['status'],'PARTIAL')

    def test_import_free_and_cycles(self):
        source = {'m':"raise RuntimeError('do not run')\nRATE=5\ndef use(): return RATE"}
        self.assertIn('m.use',impact(analyze(source),['global:m.RATE'])['affected'])
        g = analyze({'m':'A = B\nB = A\ndef use(): return B'})
        self.assertEqual(g['cycles'],[['global:m.A','global:m.B']])
        self.assertEqual(g['status'],'PARTIAL')
        self.assertEqual(changes(source,{'m':'x = ('})['status'],'UNASSESSED')
