from random import Random
from unittest import TestCase

from quality_engine.sampling import proposals, sample


class ContrastTests(TestCase):
    def run_screen(self, mode, fn, n=6, d=6, limit=210, seed=812):
        calls = {}
        def observe(j, m):
            self.assertIn(j, range(n))
            self.assertIn(m, range(1 << d))
            self.assertNotIn((j, m), calls)
            s = fn(j, m, len(calls))
            calls[j, m] = s
            return s, (s,) if s.startswith('error:') else (), ()
        result = sample(observe, n, d, limit, seed, diversity=True, hull=True,
                        neighbors=d, sweep=8, contrast=mode)
        self.assertEqual(list(calls), [(j, m) for j, m, *_ in result['trace']])
        self.assertEqual(len(calls), limit)
        self.assertEqual(sum(result['per_block']), limit)
        self.assertEqual(result['budget'], limit)
        z = result['decision']
        if mode not in (None, 'revisit'):
            self.assertEqual(z['contrast_calls']+z['contrast_reused']+z['contrast_pending'],
                             len(result['first_errors']))
        return result

    def test_first_error_and_last_step(self):
        f = lambda j,m,i: 'error:X' if not i else 'ok'
        for mode in ('opposite', 'combined', 'unrelated', 'close'):
            r = self.run_screen(mode, f, limit=1)
            self.assertEqual(r['decision']['contrast_pending'], 1)
            self.assertEqual(r['decision']['contrast_calls'], 0)
            r = self.run_screen(mode, f, limit=2)
            (_, a, *_), (j, b, *_) = r['trace']
            self.assertEqual(j, 0)
            self.assertNotEqual(a, b)
            if mode != 'unrelated':
                self.assertEqual((a ^ b).bit_count(), 1 if mode=='close' else 6)

    def test_existing_contrast_reused(self):
        r = self.run_screen('opposite', lambda j,m,i:'error:X' if i==15 else 'ok',
                            n=1, d=4, limit=16)
        self.assertEqual(r['decision']['contrast_reused'], 1)
        self.assertEqual(r['decision']['contrast_calls'], 0)

    def test_no_spurious_hit(self):
        for status in ('ok', 'unstable', 'rejected'):
            f = lambda *_: status
            baseline = self.run_screen(None, f)
            for mode in ('opposite','combined','unrelated','close','revisit'):
                r = self.run_screen(mode, f)
                self.assertEqual(r['trace'], baseline['trace'])
                self.assertEqual(r['decision']['weighted'], 0)

    def test_revisit_uses_only_observed_frequency(self):
        r = self.run_screen('revisit', lambda j,m,i:'error:X' if not i else 'ok', limit=180)
        self.assertGreater(r['decision']['weighted'], 0)
        self.assertEqual(r['decision']['contrast_calls'], 0)
        self.assertFalse(self.run_screen('revisit', lambda *_:'error:X',
                                        limit=180)['decision']['windows'])

    def test_collisions_and_order_extension(self):
        for mode in ('combined','opposite','close','unrelated','revisit','witness','bounded'):
            for d in range(2, 8):
                for seed in (5, 17, 25):
                    rng = Random(seed)
                    first = [proposals(d,'projection',seed+j,1 << d)[rng.randrange(1 << d)]
                             for j in range(5)]
                    def f(j,m,i):
                        return 'error:X' if m==first[j] else 'ok'
                    r = self.run_screen(mode, f, n=5, d=d, seed=seed, limit=5 << d)
                    self.assertEqual(r['per_block'], [1 << d]*5)
                    self.assertEqual(len(r['hits']), 5)

    def test_limit_revisit_and_require_a_repeat(self):
        first = lambda j,m,i:'error:X' if not i else 'ok'
        old = self.run_screen('combined',first,limit=240)
        witness = self.run_screen('witness',first,limit=240)
        limited = self.run_screen('bounded',first,limit=240)
        self.assertEqual(witness['trace'],self.run_screen('opposite',first,limit=240)['trace'])
        self.assertEqual(witness['decision']['weighted'],0)
        self.assertGreater(old['decision']['weighted'],6)
        self.assertEqual(limited['decision']['weighted'],6)
        # A repeated signal in one block allows a second block to receive attention.
        def repeated(j,m,i):
            return 'error:X' if i in (0,1) or (i==2 and j==1) else 'ok'
        r = self.run_screen('witness',repeated,n=12,limit=510)
        self.assertEqual(len(r['first_errors']),2)
        self.assertGreater(r['decision']['weighted'],0)

    def test_bad_settings(self):
        with self.assertRaises(ValueError):
            sample(None, 2, 4, 10, contrast='opposite')
        for mode in ('', 'unknown', False, 1):
            with self.assertRaises(ValueError):
                self.run_screen(mode, None)
