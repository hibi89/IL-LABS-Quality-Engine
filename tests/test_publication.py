from contextlib import redirect_stdout,redirect_stderr
from copy import deepcopy
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from examples.publication_study import contract,evaluate,summary,totals
from quality_engine.__main__ import main
from quality_engine.contracts import digest,pretty,read
from quality_engine.publication import Publication


class PublicationTests(unittest.TestCase):
    def setUp(self):
        self.plan = contract(30,'normal')
        self.test = Publication(self.plan)
        self.e = dict(schema=1,plan_id=digest(self.plan),boundary='normal',
                      backup=self.plan['backup'],staged=False,published=True,
                      source=deepcopy(self.plan['source']),copy=deepcopy(self.plan['copy']))

    def test_read_order_insensitive_but_history_order_sensitive(self):
        self.e['copy']['rows'].reverse()
        row = self.test.review(self.e)
        self.assertEqual(row['status'],'PASS')
        self.assertEqual(row['copy']['expected_id'],row['copy']['observed_id'])
        self.e['copy']['rows'][0]['values']['history'].reverse()
        changed = self.test.review(self.e)
        self.assertEqual(changed['status'],'FAIL')
        self.assertEqual(changed['copy']['field_counts'],{digest('history'):1})
        self.assertEqual(changed['failures'],['copy_mismatch'])
        self.assertNotIn('"history"',pretty(changed))
        self.assertNotIn('"unit"',pretty(changed))
        self.assertEqual(changed['release'],'NOT_AUTHORIZED')

    def test_equal_totals_do_not_identify_a_point(self):
        self.assertEqual(totals(self.e['copy']),totals(self.e['source']))
        result = self.test.review(dict(self.e,copy=self.e['source']))
        self.assertFalse(result['copy']['same_point'])
        self.assertEqual(result['copy']['changed'],2)
        self.assertEqual(result['status'],'FAIL')
        self.e['source']['rows'][0]['values']['approval'] = 0
        self.assertEqual(self.test.review(self.e)['failures'],['source_mismatch'])

    def test_storage_and_approval_failures_separate(self):
        point = dict(self.e['copy'],point='9'*64)
        result = self.test.review(dict(self.e,copy=point,backup='1'*64))
        self.assertEqual(result['failures'],['unexpected_backup','copy_mismatch'])
        self.assertEqual(result['copy']['changed'],0)
        self.assertFalse(result['copy']['same_point'])
        self.e['copy']['meta']['revision'] = 'private'
        self.assertEqual(self.test.review(self.e)['copy']['metadata'],[digest('revision')])

    def test_ambiguous_or_partial_read_is_not_a_clean_result(self):
        for key in ('boundary','staged','published','backup','source','copy'):
            result = self.test.review(dict(self.e,**{key:None}))
            self.assertEqual(result['status'],'HOLD')
            self.assertFalse(result['retry'])
            self.assertTrue(result['incomplete'])
        for key in ('source','copy'):
            part = dict(self.e[key],complete=False,rows=[])
            report = self.test.review(dict(self.e,**{key:part}))
            self.assertEqual(report['status'],'HOLD')
            self.assertFalse(report[key]['match'])
        result = self.test.review(dict(self.e,source=None,copy=self.e['source']))
        self.assertEqual(result['status'],'HOLD')
        self.assertEqual(result['failures'],['copy_mismatch'])

    def test_final_copy_and_staging_are_distinct(self):
        earlier = dict(self.plan,boundary='before')
        test = Publication(earlier)
        evidence = dict(self.e,boundary='before',published=False,staged=True,copy=None,
                        plan_id=digest(earlier))
        res = test.review(evidence)
        self.assertTrue(res['quarantine'])
        self.assertFalse(res['published'])
        self.assertEqual(res['status'],'PASS')
        self.assertEqual(test.review(dict(evidence,published=True,copy=self.e['copy']))['status'],'FAIL')
        self.assertEqual(test.review(dict(evidence,copy=self.e['copy']))['status'],'HOLD')
        self.assertEqual(test.review(dict(evidence,boundary='normal'))['status'],'HOLD')

    def test_absent_duplicate_and_extra_keys(self):
        rows = self.e['copy']['rows']
        removed = rows.pop()
        rows.extend([rows[0],dict(rows[1],key='private')])
        report = self.test.review(self.e)
        self.assertEqual(report['status'],'FAIL')
        self.assertEqual(report['copy']['duplicates'],[digest(rows[0]['key'])])
        self.assertEqual(report['copy']['extra'],[digest('private')])
        self.assertEqual(report['copy']['missing'],[digest(removed['key'])])
        self.assertNotIn('private',pretty(report))
        with self.assertRaises(ValueError):
            Publication(dict(self.plan,copy=self.e['copy']))

    def test_frozen_input_and_malformed_data(self):
        self.plan['copy']['rows'].clear()
        self.assertEqual(self.test.review(self.e)['status'],'PASS')
        for patch in (dict(schema=True),dict(backup='0'),dict(staged=0),dict(published='yes'),
                      dict(boundary='suspected'),dict(plan_id='a'*64),dict(extra=True),
                      dict(source=dict(self.e['source'],complete=None))):
            with self.assertRaises(ValueError):
                self.test.review(dict(self.e,**patch))
        with self.assertRaises(ValueError):
            Publication(dict(self.plan,source=dict(self.plan['source'],complete=False)))
        self.test.boundary = 'after'
        with self.assertRaises(ValueError):
            self.test.review(self.e)

    def test_report_caps_row_details(self):
        rows = [dict(key=i,values=dict(cost=i)) for i in range(64)]
        plan = dict(self.plan,copy=dict(self.plan['copy'],rows=rows))
        wrong = dict(self.e['copy'],rows=[dict(key=i,values=dict(cost=None)) for i in range(64)])
        res = Publication(plan).review(dict(self.e,plan_id=digest(plan),copy=wrong))['copy']
        self.assertEqual((res['changed'],len(res['differences']),res['truncated']),(64,16,True))

    def test_cli(self):
        with TemporaryDirectory() as tmp,redirect_stdout(StringIO()),redirect_stderr(StringIO()):
            root = Path(tmp)
            plan,evidence = root/'ref.json',root/'read.json'
            plan.write_text(pretty(self.plan),encoding='utf8')
            def check(folder,value,code):
                evidence.write_text(pretty(value),encoding='utf8')
                self.assertEqual(main(['publication',str(plan),str(evidence),'--out',str(root/folder)]),code)
            check('ok',self.e,0)
            check('bad',dict(self.e,copy=self.e['source']),1)
            check('missing',dict(self.e,copy=None),1)
            check('invalid',dict(self.e,plan_id='old'),2)
            self.assertEqual(read(root/'missing'/'publication.json')['status'],'HOLD')

    def test_disk_process_boundaries(self):
        rows = evaluate(421)
        by_name = {r['mode']:r for r in rows}
        self.assertEqual(len(list(summary(rows,[421]))),36)
        self.assertEqual(by_name['before']['exit'],51)
        self.assertEqual(by_name['after']['exit'],52)
        self.assertEqual(by_name['early']['complete'],'FAIL')
        self.assertEqual(by_name['history']['current'],'PASS')
        self.assertEqual(by_name['history']['complete'],'FAIL')
        self.assertEqual(by_name['latest']['totals'],'PASS')
