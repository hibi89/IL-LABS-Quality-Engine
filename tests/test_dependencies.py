from unittest import TestCase
from quality_engine.dependencies import analyze, impact


class Graph(TestCase):
    sources = {'pkg.calc':'def fee(x): return x+1',
               'pkg.app':'''from .calc import fee as add
class View:
    def line(self,x): return add(x)
    def show(self,x): return self.line(x)
def caller(fn): return fn()
def separate(): return 42
'''}

    def test_reference(self):
        events = [dict(function='pkg.calc.fee',reads=['input:price'],writes=['state:total']),
                  dict(function='pkg.app.View.show',reads=['state:total'],writes=['log:event','output:cost'])]
        graph = analyze(self.sources,events)
        self.assertEqual({(a,b) for a,b,k in graph['edges'] if k=='static'},
                         {('pkg.calc.fee','pkg.app.View.line'),('pkg.app.View.line','pkg.app.View.show')})
        info = impact(graph,['input:price'])
        self.assertEqual(set(info['affected']),set(graph['nodes'])-{'pkg.app.separate','pkg.app.caller'})
        self.assertEqual(info['unresolved'],1)
        self.assertEqual(info['status'],'PARTIAL')

    def test_cycles(self):
        graph = analyze({'a':'def x(): return y()\ndef y(): return x()\ndef z(): return z()'})
        self.assertEqual(graph['cycles'],[['a.x','a.y'],['a.z']])
        self.assertEqual(impact(graph,['a.x'])['affected'],['a.x','a.y'])

    def test_shadow(self):
        g = analyze({'m':'def fn(): pass\ndef a(fn): fn()\ndef b():\n fn = other\n fn()'})
        self.assertFalse(g['edges'])
        self.assertEqual(len(g['unknown']),2)

    def test_no_execution(self):
        self.assertEqual(analyze({'x':'raise Exception()\ndef x(): pass'})['nodes'],['x.x'])
        self.assertEqual(analyze({'x':'('})['status'],'PARTIAL')
        self.assertEqual(analyze({'x':'?'},language='other')['status'],'UNASSESSED')
        with self.assertRaises(ValueError):
            analyze(self.sources,[dict(function='x',reads=[],writes=[])])
        with self.assertRaises(ValueError):
            impact(analyze(self.sources),['missing'])
