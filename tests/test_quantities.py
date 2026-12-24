from contextlib import redirect_stdout, redirect_stderr
from fractions import Fraction
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples.quantity_fixture import DOCUMENT, example, write
from quality_engine.__main__ import main
from quality_engine.contracts import digest, read
from quality_engine.quantities import Scale, assess, decimal, derive, rounded
from quality_engine.reference import Reference


class Arithmetic(unittest.TestCase):
    def test_signed_ties_and_carry(self):
        for text,n,answer in [('0.005',2,'0.01'),('-0.005',2,'-0.01'),('-0.49',0,'0'),
                              ('9.995',2,'10.00'),('-10.5',0,'-11'),('0',0,'0'),
                              ('0.0000000000000000005',18,'0.000000000000000001')]:
            self.assertEqual(rounded(decimal(text),n),answer)
        self.assertEqual(rounded(Fraction(1,3),3),'0.333')
        self.assertEqual(rounded(9,2),'9.00')
        with self.assertRaises(ValueError):
            rounded(1.0,2)

    def test_decimal_grammar(self):
        for bad in ['-','0x40','1.','1/8','1e2','+1','０',' 1','1\n','NaN','05','9'*65,
                    '1_2',1.1,True,None,'=a/b',{'number':1}]:
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                decimal(bad)
        self.assertEqual(decimal('-0.00'),0)

    def test_display_then_approval(self):
        for sign in ('','-'):
            policy = Scale('same',1,2)
            hold = policy.inspect(sign+'84.449')
            self.assertEqual((hold.state,hold.reason),('HOLD','rounding_conflict'))
            self.assertEqual((hold.displayed,hold.rechecked),(sign+'84.45',sign+'84.5'))
            self.assertEqual(policy.inspect(sign+'84.445'),hold)
            self.assertEqual(policy.inspect(sign+'84.444').value,sign+'84.4')
            self.assertEqual(policy.inspect(sign+'84.45').value,sign+'84.5')
            self.assertEqual(policy.inspect(sign+'84.449'),Scale('to_percent',1,2).inspect(sign+'0.84449'))
            self.assertEqual(Scale('same',1,'raw').inspect(sign+'84.449').value,sign+'84.4')
        self.assertEqual(Scale('same',2,0).inspect('1.01').state,'HOLD')
        self.assertEqual(Scale('same',2,None).inspect('1.01').state,'UNASSESSED')

    def test_absent_values(self):
        policy = Scale('same',1,'raw')
        for item in [policy.inspect(None),policy.ratio(None,'1','1',tolerance='0'),
                     policy.ratio('0',None,'0',tolerance='0'),policy.ratio('1','1',None,tolerance='0')]:
            self.assertEqual(item.state,'UNASSESSED')
            with self.assertRaises(ValueError):
                item.payload()
        self.assertEqual(policy.ratio('1','-0',None,tolerance='0').reason,'zero_denominator')

    def test_cache_boundaries_in_final_units(self):
        policy = Scale('to_percent',1,2)
        def check(stored):
            return policy.ratio('1','2',stored,tolerance='0.000000000001')
        for stored in ['0.50000000000001','0.49999999999999','0.500000000000009','0.5']:
            self.assertEqual(check(stored).payload(),dict(state='VALUE',value='50.0'))
        for stored in ['0.500000000000011','0.499999999999989']:
            self.assertEqual(check(stored).reason,'stored_difference')
        self.assertEqual(policy.ratio('2','-3','-0.66666666666667',tolerance='0.000000000001').value,'-66.7')
        self.assertEqual(policy.ratio('84449','100000','0.84449',tolerance='0').reason,'rounding_conflict')
        with self.assertRaises(ValueError):
            check('0.5%')
        with self.assertRaises(ValueError):
            policy.ratio('0','1','0',tolerance='-0.1')

    def test_valid_large_result(self):
        # A 64-digit numerator and a tiny denominator can produce >64 significant positions.
        value = Scale('to_percent',18,18).ratio('9'*64,'0.'+'0'*61+'1','0',tolerance='9'*64)
        self.assertEqual(value.state,'HOLD')
        value = Scale('to_percent',18,18).ratio('9'*64,'1','9'*64,tolerance='0')
        self.assertEqual(value.value,'9'*64+'00.'+'0'*18)

    def test_closed_requests(self):
        for args in [('auto',0,1),('same',True,'raw'),('same',0,1.0),('same',19,0),
                     ('same',-1,0),('same',0,'unknown'),('same',0,False)]:
            with self.assertRaises(ValueError):
                Scale(*args)
        data = example()[0]['cases'][0]['input']
        for bad in [None,{},dict(data,operation='eval'),dict(data,formula='1+1'),
                    dict(data,operation='ratio'),dict(data,stored=10)]:
            with self.assertRaises(ValueError):
                assess(bad)


class NumericEvidence(unittest.TestCase):
    def setUp(self):
        self.spec,self.evidence = example()
        self.manifest,self.scope = derive(self.spec)
        self.docs = {'meter':DOCUMENT}
        self.table = Reference(self.manifest,self.docs)

    def test_independent_observations(self):
        self.assertEqual(self.scope['manifest_id'],digest(self.manifest))
        self.assertEqual(self.scope['state'],'PENDING_EVIDENCE')
        report = self.table.review(self.evidence)
        self.assertEqual(report['status'],'HOLD')
        self.assertEqual(report['counts'],dict(PASS=2,HOLD=1,UNASSESSED=1))
        self.assertEqual(report['cases'][1]['reason'],'expected_hold')
        self.evidence['rows'][1]['value'] = dict(state='VALUE',value='84.4')
        revised = self.table.review(self.evidence)
        self.assertEqual(revised['cases'][1]['reason'],'missed_hold')
        self.assertEqual(revised['cases'][1]['rules'],['read'])
        self.assertEqual(revised['counts'],dict(PASS=2,FAIL=1,UNASSESSED=1))

    def test_sources_and_version(self):
        with self.assertRaises(ValueError):
            Reference(dict(self.manifest,schema=1),self.docs)
        for docs,answer in [({},dict(UNASSESSED=4)),({'meter':b'new'},dict(HOLD=4))]:
            self.assertEqual(Reference(self.manifest,docs).review(self.evidence)['counts'],answer)
        self.spec['cases'][1]['expect'] = {'state':'VALUE','value':'84.4'}
        with self.assertRaises(ValueError):
            derive(self.spec)

    def test_hold_and_example_conflict_even_with_identical_payload(self):
        row = self.manifest['cases'][1]
        self.manifest['cases'].append(dict(row,kind='example'))
        ref = Reference(self.manifest,self.docs)
        self.assertEqual(ref(row['index'],row['input'],row['expect']).reason,'conflict')

    def test_cli(self):
        with TemporaryDirectory() as tmp,redirect_stdout(StringIO()),redirect_stderr(StringIO()):
            root = Path(tmp)/'비교'
            write(root)
            path = root/'compiled'
            self.assertEqual(main(['quantities',str(root/'quantities.json'),'--out',str(path)]),0)
            self.assertEqual(read(path/'spec.json'),self.manifest)
            self.assertEqual(read(path/'scope.json'),self.scope)
            self.assertEqual(main(['quantities',str(path/'spec.json'),'--out',str(root/'bad')]),2)
            self.assertFalse((root/'bad').exists())
            self.assertEqual(main(['reference',str(path/'spec.json'),str(root/'observations.json'),
                                   '--document','meter',str(root/'rules.txt'),'--out',str(root/'result')]),1)
            self.assertEqual(read(root/'result'/'reference.json')['counts'],dict(PASS=2,HOLD=1,UNASSESSED=1))

    def test_integer_control(self):
        from examples.quantity_study import measure
        rows = {(r['mode'],r['method']):r for r in measure(41)}
        self.assertEqual(len(rows),10)
        self.assertEqual(rows['clean','verified']['hold_kept'],113)
        self.assertEqual(rows['shared','verified']['tp'],393)
        self.assertEqual(rows['shared','pair']['tp'],0)
        self.assertEqual(rows['clean','raw']['fp'],112)
        self.assertEqual(rows['shared','raw']['fn'],112)
        self.assertEqual(rows['shared','changed']['held_positive'],393)
        self.assertEqual(rows['clean','missing']['unknown_kept'],1)
