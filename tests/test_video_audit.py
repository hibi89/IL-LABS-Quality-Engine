import unittest
from quality_engine.video_audit import W,H,features,summarize,compare_clips,segment


def card(start,light=220):
    return bytes([light if start<=x<start+24 and 50<y<110 else 0
                  for y in range(H) for x in range(W) for c in range(3)])


class Audit(unittest.TestCase):
    def test_balance(self):
        self.assertGreater(features(card(33))[1][0],features(card(1))[1][0])

    def test_edges(self):
        self.assertGreater(features(card(33))[1][1],features(card(1))[1][1])
        self.assertGreater(features(card(33))[1][2],features(card(33,40))[1][2])

    def test_length(self):
        with self.assertRaises(ValueError):
            features(b'bad')
        with self.assertRaises(ValueError):
            summarize([],30)
        with self.assertRaises(ValueError):
            compare_clips(summarize([card(1)]*2,30),summarize([card(1)]*3,30))

    def test_cuts(self):
        sample=summarize([bytes(W*H*3)]*2+[bytes([255])*W*H*3]*2,30)
        self.assertEqual(sample['cuts'],[2])
        self.assertEqual(segment(sample,0,4)['metrics']['motion'],0)

    def test_order(self):
        a=summarize([card(33)]*2,30)
        b=summarize([card(1),card(2)],30)
        self.assertEqual(set(compare_clips(a,a)['overall']['preference'].values()),{'tie'})
        for k,v in compare_clips(a,b)['overall']['delta'].items():
            self.assertEqual(-v,compare_clips(b,a)['overall']['delta'][k])
