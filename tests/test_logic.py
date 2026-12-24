import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from quality_engine.__main__ import main
from quality_engine.logic import analyze, frame, intervene, check_link, paired_claims


class Logic(TestCase):
    reference = '온도가 낮으면 관리자가 2026-01-02에 장치를 작동했습니다.'

    def test_five_slots(self):
        self.assertEqual(frame(self.reference),dict(subject='관리자',action='작동',
                         target='장치',time=['2026-01-02'],condition='온도가 낮으면',negative=False))
        for a,b,k in [('관리자','작업자','subject'),('작동','설치','action'),
                      ('장치','보일러','target'),('01-02','01-03','time'),('낮으면','높으면','condition')]:
            with self.subTest(k=k):
                self.assertIn(k+'_difference',analyze(self.reference.replace(a,b),self.reference)['signals'])
        self.assertEqual(analyze(self.reference,self.reference)['signals'],[])
        self.assertIn('condition_omitted',analyze('관리자가 장치를 작동했습니다.',self.reference)['signals'])

    def test_polarity_scope(self):
        a = '관리자가 장치를 작동했습니다. '
        b = '관리자가 장치를 작동하지 않았습니다.'
        self.assertIn('incompatible_polarity',analyze(a+b)['signals'])
        for changed in ('어제 '+b,'온도가 낮으면 '+b,b.replace('장치','보일러'),b.replace('관리자','작업자')):
            self.assertFalse(analyze(a+changed)['signals'])
        self.assertIsNone(frame('확인했습니다.')['subject'])

    def test_causal_link(self):
        r='직원이 점검을 완료했기 때문에 기사가 운행을 시작했습니다.'
        s='기사가 운행을 시작했기 때문에 직원이 점검을 완료했습니다.'
        self.assertIn('reversed_link',analyze(s,r)['signals'])
        self.assertEqual(analyze(r,r)['causal'][0]['status'],'reported_in_evidence')
        self.assertEqual(analyze(r)['causal'][0]['status'],'unverified')
        self.assertFalse(analyze('직원이 점검을 완료했습니다. 기사가 운행을 시작했습니다.')['causal'])

    def test_time(self):
        s='직원이 2026-03-02에 점검을 완료했기 때문에 기사가 2026-03-01에 운행을 시작했습니다.'
        self.assertIn('cause_after_effect',analyze(s)['signals'])
        for d in ['02-28','03-01','02-31']:
            self.assertEqual(analyze(s.replace('03-02',d))['causal'][0]['status'],'unverified')

    def test_paired(self):
        row={'old':dict(color='red',size=1),'new':dict(color='red',size=2)}
        checks=paired_claims(row,'색상은 같고 크기가 바뀌었습니다.')
        self.assertEqual(len(checks),2)
        self.assertTrue(all(x['observed_change']==x['claimed_change'] for x in checks))
        self.assertFalse(paired_claims(dict(row,third=row['old']),'색상이 같습니다.'))
        self.assertFalse(paired_claims(row,'크기 또는 색상이 바뀌었습니다.'))

    def test_trial(self):
        calls=[]
        def f(x):
            calls.append(x['v'])
            return dict(value=x['v']*2,constant=0,unstable=len(calls))
        result=intervene(f,dict(v=1),dict(v=3))
        self.assertEqual(calls,[1,3,3,1])
        self.assertEqual(check_link(result,'v','value'),'observed_change')
        self.assertEqual(check_link(result,'v','unstable'),'unstable')
        self.assertEqual(check_link(result,'v','constant'),'no_change_in_trial')
        self.assertEqual(check_link(result,'constant','v'),'not_tested')
        for a,b in [({},{}),({'a':1,'b':1},{'a':2,'b':2}),({'a':[1]},{'a':[2]})]:
            with self.assertRaises(ValueError):
                intervene(f,a,b)

    def test_cli(self):
        with TemporaryDirectory() as d:
            p=Path(d)
            (p/'claims').write_text(json.dumps([dict(claim=self.reference)]))
            self.assertEqual(main(['claims',str(p/'claims'),'--out',str(p/'out')]),0)
            self.assertEqual(json.loads((p/'out/claims.json').read_text())['rows'][0]['events'][0]['target'],'장치')
            (p/'rows').write_text(json.dumps([dict(note=self.reference)]*6))
            self.assertEqual(main(['logic',str(p/'rows'),str(p/'rows'),'--out',str(p/'result')]),0)
            r=json.loads((p/'result/logic.json').read_text())
            self.assertEqual(r['scope'],'advisory_only')
            self.assertEqual(r['rows'][0]['logic']['note']['events'][0]['subject'],'관리자')

    def test_omission(self):
        self.assertIsNone(frame('보관하는 상자 또는 봉투를 확인하세요.')['subject'])
        self.assertIsNone(frame('같은 파일을 같이 확인합니다.')['subject'])
        self.assertEqual(frame('직원이 선택한 물품을 담당자가 전달했습니다.')['subject'],'담당자')
        self.assertEqual(frame('동료가 지정한 도구를 사용했습니다.')['target'],'도구')

    def test_temporal_qualifier(self):
        event=frame('현재 허용 범위에서 작업자가 장치를 확인했습니다.')
        self.assertEqual(event['condition'],'현재 허용 범위에서')
        self.assertEqual(event['time'],['현재'])
        self.assertEqual(event['subject'],'작업자')
