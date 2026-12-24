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

    def test_both_revisions(self):
        from quality_engine.dependencies import changes
        old = {'f':'def cost(x): return x+1\ndef use(x): return cost(x)\ndef old(): pass'}
        new = {'f':'def cost(x): return x+2\ndef use(x): return cost(x)\nasync def fresh(): pass'}
        event = dict(function='f.use',reads=['input:units'],writes=['output:price'])
        r = changes(old,new,previous=[event])
        self.assertEqual(r['modified'],['f.cost'])
        self.assertEqual(r['added'],['f.fresh'])
        self.assertEqual(r['removed'],['f.old'])
        self.assertEqual(r['previous']['affected'],['f.cost','f.old','f.use','output:price'])
        self.assertEqual(r['current']['affected'],['f.cost','f.fresh','f.use'])
        self.assertFalse(r['observed_after'])
        after = changes(old,new,current=[event])
        self.assertIn('output:price',after['current']['affected'])
        self.assertTrue(after['observed_after'])
        self.assertFalse(changes(old,{'f':old['f']+' # comment'})['modified'])

    def test_nested_and_incomplete(self):
        from quality_engine.dependencies import changes
        old = {'m':'class View:\n def f(self):\n  def inner(): return 1\n  return inner()'}
        new = {'m':'a=1\n'+old['m'].replace('return 1','return 2')}
        r = changes(old,new)
        self.assertEqual(r['modified'],['m.View.f','m.View.f.inner'])
        self.assertEqual(r['status'],'PARTIAL')
        self.assertEqual(r['module_changes'],['m'])
        self.assertEqual(changes(old,{'m':'def f('})['status'],'UNASSESSED')
        duplicate = {'m':'def fee(): pass\ndef fee(): pass'}
        self.assertEqual(changes(duplicate,duplicate)['ambiguous'],['m.fee'])

    def test_unbound_candidate_and_scope(self):
        from hashlib import sha256
        from quality_engine.dependencies import candidate_impact
        source = 'def fee(): return 1'
        key = sha256(source.encode()).hexdigest()
        for modules in ({},{'a':source,'b':source},{'m':'pass'}):
            self.assertEqual(candidate_impact(modules,[],key,b'pass')['status'],'UNASSESSED')
        self.assertEqual(candidate_impact({'m':source},[],key,b'\xff')['status'],'UNASSESSED')
        self.assertEqual(candidate_impact({'m':source},[],key,b'pass')['removed'],['m.fee'])
