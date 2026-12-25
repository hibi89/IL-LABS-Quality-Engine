import unittest
from quality_engine.scene_intent import classify,compare,PROFILES,heading


def shots(word='EXAMPLE',still=.95):
    return [dict(start=30*i,end=30*(i+1),seconds=1.,word='EXAMPLE' if i<2 else word,
            width=.2 if i<2 else .7,graphic=0.,still=0. if i<2 else still) for i in range(3)]


class Roles(unittest.TestCase):
    def test_heading_empty(self):
        self.assertEqual(heading(bytes(80*80),80,80),('',0.))

    def test_identity_and_scale(self):
        for token in ('','DIFFERENT'):
            self.assertNotEqual(classify(shots(token))['genre'],'brand_promo')
        items=shots()
        items[-1]['width']=.2
        self.assertNotEqual(classify(items)['genre'],'brand_promo')

    def test_hold(self):
        self.assertEqual(classify(shots())['shots'][-1]['role'],'brand_hold')
        self.assertEqual(classify(shots(still=0.))['shots'][-1]['role'],'brand_live')
        self.assertTrue(all(sum(w)==100 for w in PROFILES.values()))

    def test_ambiguous(self):
        self.assertEqual(classify(shots()[:1])['genre'],'unknown')
        self.assertRaises(ValueError,classify,[])

    def test_symmetry(self):
        def item(still,v):
            return dict(rows=[((v,.6,.7,.8),1.)]*90,cuts=[30,60],fps=30),classify(shots(still=still))
        a,b=item(.1,.5),item(.9,.75)
        first,second=compare(a,b),compare(b,a)
        for key in ('shared','own'):
            self.assertEqual(first['total'][key],second['total'][key][::-1])
        self.assertEqual(first['total']['as_A'],second['total']['as_B'][::-1])
        self.assertEqual(compare(a,a)['decision'],'tie')
        b[0]['fps']=24
        self.assertRaises(ValueError,compare,a,b)
