"""Korean copy cues and pair-specific learning from opt-in human panel files."""
from collections import Counter
from pathlib import Path
import argparse
import re
import json

CUES = {
    'challenge': r'잖아|문제|불편|곤란|실수|어떡|망쳤|걱정',
    'reversal': r'일부러|사실은|오히려|반전|그런데|알고 보니',
    'curiosity': r'왜|어떻게|무엇|뭐야|궁금',
    'purpose': r'려고|려구|게[.!]?$|기 위해|덕분|때문|니까',
    'invitation': r'너도|당신도|같이|함께|해볼래|보실래',
    'transaction': r'주문|구매|결제|예약|매장 찾기|장바구니',
    'consumption': r'먹|마시|한입|찍어|맛보|바삭|달콤|촉촉',
}


def language(texts):
    result=[]
    pending=False
    for t in texts:
        tags=[k for k,p in CUES.items() if re.search(p,t)]
        mood='unclear'
        if 'invitation' in tags:
            mood='participation'
        elif 'curiosity' in tags:
            mood='curiosity'
            pending=True
        elif pending and 'purpose' in tags:
            tags.append('answer_candidate')
            pending=False
            mood='resolution'
        elif 'reversal' in tags:
            mood='playful_reversal'
        elif 'challenge' in tags:
            mood='tension'
        result.append(dict(tags=tags,intended_tone=mood))
    return result


def assess(data,captions):
    results=[]
    for clip,texts in zip(data['clips'],captions,strict=True):
        shots=clip['shots']
        if len(texts)!=len(shots) or not all(isinstance(x,str) for x in texts):
            raise ValueError('one transcript string per detected shot required')
        cues=language(texts)
        for cue,shot in zip(cues,shots):
            flags=[]
            if shot['still']>=.65:
                flags.append('low_change_after_message' if shot['role']=='brand_hold' else 'low_change')
            if shot['graphic']>.65:
                flags.append('graphic_style')
            cue.update(start=shot['start']/data['fps'],role=shot['role'],signals=flags)
        tags=set(t for c in cues for t in c['tags'])
        results.append(dict(scenes=cues,brand_repetition=clip['prior_matches']>=2,
            reason_shown='answer_candidate' in tags,consumption_cue='consumption' in tags,
            viewer_address='invitation' in tags,transaction_cue='transaction' in tags,
            exit_watch=[s['start'] for s in cues if any('low_change' in f for f in s['signals'])]))
    return results


def panel(records,pair,duration):
    """Uniform Dirichlet prior over A/tie/B. No inference from empty samples."""
    ids=set()
    votes={key:Counter() for key in ('preference','purchase','persuasion')}
    exits={'A':[],'B':[]}
    order=Counter()
    for row in records:
        if (row['pair']!=pair or row['source']!='human' or row['order'] not in ('AB','BA')
                or not row['id'] or row['id'] in ids):
            raise ValueError('incompatible or duplicate response')
        ids.add(row['id'])
        order[row['order']]+=1
        for side in exits:
            point=row['exit'][side]
            if point is not None:
                if type(point) not in (float,int) or not 0<=point<duration:
                    raise ValueError('invalid skip time')
                exits[side].append(point)
        for key,counts in votes.items():
            value=row[key]
            if value not in ('A','tie','B','skip'):
                raise ValueError('invalid ballot')
            if value!='skip':
                counts[value]+=1
    estimates={}
    for key,c in votes.items():
        n=c.total()
        # A three-outcome model keeps ties visible. No forced winner.
        estimates[key]=dict(n=n,counts=dict(c),
                posterior_mean={s:(1+c[s])/(n+3) for s in ('A','tie','B')} if n else None)
    return dict(respondents=len(ids),orders=dict(order),votes=estimates,
                early_stop={s:dict(n=len(t),seconds=sorted(t),fraction=len(t)/len(ids) if ids else None)
                            for s,t in exits.items()})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('visual')
    p.add_argument('copy')
    p.add_argument('responses',nargs='*')
    a=p.parse_args()
    def read(f):
        return json.loads(Path(f).read_text(encoding='utf-8'))
    data,copy=read(a.visual),read(a.copy)
    duration=data['parts'][-1]['frames'][1]/data['fps']
    print(json.dumps(dict(cues=assess(data,copy['captions']),
        panel=panel([read(f) for f in a.responses],copy['pair'],duration)),ensure_ascii=False,indent=2))
