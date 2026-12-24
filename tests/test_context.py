from unittest import TestCase
from quality_engine.context import ContextModel, contrast


class Meaning(TestCase):
    def setUp(self):
        self.one = dict(color='green', active=True, note='오늘은 사용 가능한 좌석이 있습니다.')
        self.two = dict(color='red', active=False, note='남아 있는 자리가 없습니다.')
        self.model = ContextModel([self.one,self.two]*4)

    def test_context(self):
        self.assertEqual(list(self.model.languages),['note'])
        self.assertFalse(self.model.inspect(self.one)['alerts'])
        changed=dict(self.one,note=self.two['note'])
        self.assertEqual(self.model.inspect(changed)['language']['note']['signal'],'context_conflict')

    def test_terms(self):
        self.assertEqual(contrast('모든 값이 같습니다.', '모든 값이 다릅니다.'),'opposite')
        self.assertEqual(contrast('신청 가능합니다.', '신청 가능하지 않습니다.'),'negation')
        self.assertEqual(contrast('only 30 seats','only 20 seats'),'number')
        self.assertFalse(contrast('모두 같습니다.', '전부 동일합니다.'))

    def test_weak_signals(self):
        for v in ['','밖에 보이는 꽃밭에는 노란 해바라기가 활짝 피었습니다.']:
            self.assertTrue(self.model.inspect(dict(self.one,note=v))['alerts'])
        self.assertFalse(self.model.inspect(dict(self.one,note=self.one['note'][:-1]))['alerts'])

    def test_no_text(self):
        model=ContextModel([dict(tag='z1f5ab10de23',q=i,p=i*i,t=i*i+i) for i in range(8)])
        self.assertFalse(model.languages)
        self.assertTrue(model.inspect(dict(q=3,p=9,t=13))['alerts'])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            ContextModel([{}]*1001)

    def test_cli(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from quality_engine.__main__ import main
        import json
        with TemporaryDirectory() as d:
            p=Path(d)
            (p/'ref').write_text(json.dumps([self.one,self.two]*4))
            (p/'new').write_text(json.dumps([self.one,dict(self.one,note=self.two['note'])]))
            self.assertEqual(main(['context',str(p/'ref'),str(p/'new'),'--out',str(p/'out')]),0)
            r=json.loads((p/'out/context.json').read_bytes())
            self.assertEqual(r['scope'],'advisory_only')
            self.assertFalse(r['rows'][0]['alerts'])
            self.assertTrue(r['rows'][1]['alerts'])
