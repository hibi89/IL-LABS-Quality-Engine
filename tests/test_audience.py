from unittest import TestCase
from quality_engine.audience import panel,language,assess

class Audience(TestCase):
    def setUp(self):
        self.sample=dict(pair='x',id='one',order='BA',source='human',
            exit={'A':2.5,'B':None},preference='A',purchase='tie',persuasion='skip')

    def test_unavailable(self):
        r=panel([],'x',9)
        self.assertIsNone(r['votes']['purchase']['posterior_mean'])
        self.assertIsNone(r['early_stop']['A']['fraction'])

    def test_learning(self):
        s=self.sample
        r=panel([s,dict(s,id='two',order='AB')],'x',9)
        self.assertEqual(r['votes']['preference']['posterior_mean']['A'],.6)
        self.assertEqual(r['votes']['purchase']['counts'],{'tie':2})
        self.assertIsNone(r['votes']['persuasion']['posterior_mean'])
        self.assertEqual(r['early_stop']['B']['fraction'],0)

    def test_reject(self):
        s=self.sample
        for rows in ([s,s],[dict(s,pair='y')],[dict(s,exit={'A':9,'B':None})],[dict(s,source='ai')]):
            with self.assertRaises(ValueError):
                panel(rows,'x',9)

    def test_copy(self):
        self.assertEqual(language(['어떻게?','편리하게!'])[1]['intended_tone'],'resolution')
        self.assertEqual(language(['안녕'])[0]['intended_tone'],'unclear')
        with self.assertRaises(ValueError):
            assess(dict(clips=[dict(shots=[])]),[['x']])
