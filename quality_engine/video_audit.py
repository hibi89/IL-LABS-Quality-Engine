"""Offline, heuristic visual comparison for aligned 9:16 CFR clips.
No reference labels, OCR, audio analysis or learned preference model.
"""
from collections import Counter
from fractions import Fraction
from pathlib import Path
from statistics import mean
import argparse
import json
import subprocess

W,H=90,160
KEYS=('balance','clearance','contrast','palette','motion','continuity')
WEIGHTS={'equal':(1,1,1,1,1,1),'poster':(20,20,25,20,5,10),
         'flow':(10,10,10,10,30,30)}


def clamp(x):
    return min(1.,max(0.,x))


def features(rgb):
    if len(rgb)!=W*H*3:
        raise ValueError('truncated frame')
    pix=list(zip(rgb[::3],rgb[1::3],rgb[2::3]))
    y=[(54*r+183*g+19*b)>>8 for r,g,b in pix]
    bins=Counter()
    for r,g,b in pix:
        hi,lo=max(r,g,b),min(r,g,b)
        if hi-lo<24:
            continue
        h=((g-b)/(hi-lo) if hi==r else 2+(b-r)/(hi-lo) if hi==g else 4+(r-g)/(hi-lo))
        bins[round(h*2)%12]+=hi-lo
    # Fraction of chroma in the strongest 90 degree hue arc.
    palette=max(sum(bins[(i+j)%12] for j in range(3)) for i in range(12))/max(1,bins.total())
    total=sx=sy=risk=0
    edges=[]
    for j in range(1,H):
        for i in range(1,W):
            k=j*W+i
            e=max(abs(y[k]-y[k-1]),abs(y[k]-y[k-W]))
            if e<=12:
                continue
            w=e-12
            edges.append(e)
            total+=w
            sx+=i*w
            sy+=j*w
            if i<.05*W or i>.88*W or j<.08*H or j>.82*H:
                risk+=w
    if not total:
        return y,(0.,0.,0.,0.)
    xbar,ybar=sx/total/W,sy/total/H
    balance=clamp(1-2*((xbar-.5)**2+(ybar-.5)**2)**.5)
    contrast=clamp(sorted(edges)[int(.9*len(edges))]/150)
    return y,(balance,1-risk/total,contrast,palette if bins else .5)


def summarize(frames, fps):
    if not 1<=fps<=120:
        raise ValueError('unsupported fps')
    last=None
    rows=[]
    cuts=[]
    for n,rgb in enumerate(frames):
        y,spatial=features(rgb)
        change=mean(abs(a-b) for a,b in zip(y,last)) if last else None
        if change is not None and change>=30:
            cuts.append(n)
        last=y
        rows.append((spatial,change))
    if len(rows)<2:
        raise ValueError('need two frames')
    return dict(fps=fps,cuts=cuts,rows=rows)


def segment(data,start,end):
    if not 0<=start<end<=len(data['rows']):
        raise ValueError('invalid interval')
    rows=data['rows'][start:end]
    spatial=[mean(col) for col in zip(*(r[0] for r in rows))]
    diffs=[r[1]*data['fps']/30 for r in rows[1:] if r[1]<30]
    # Reward visible but restrained within-shot change. Cut frames excluded.
    movement=mean(min(clamp(d/1.5),clamp((15-d)/9)) for d in diffs) if diffs else 0.
    # Include cut into this segment so the cost of an abrupt switch is visible.
    jumps=[r[1] for r in rows if r[1] is not None and r[1]>=30]
    continuity=1-mean(clamp((d-30)/70) for d in jumps) if jumps else 1.
    values=spatial+[movement,continuity]
    scores={name:round(100*sum(a*b for a,b in zip(values,w))/sum(w),2)
            for name,w in WEIGHTS.items()}
    return dict(frames=[start,end],metrics=dict(zip(KEYS,[round(x*100,2) for x in values])),
                scores=scores)


def compare_clips(a,b):
    n=len(a['rows'])
    if a['fps']!=b['fps'] or n!=len(b['rows']):
        raise ValueError('align fps and frame count first')
    boundaries=sorted({0,n,*a['cuts'],*b['cuts']})
    def pair(i,j):
        x,y=segment(a,i,j),segment(b,i,j)
        delta={k:round(y['scores'][k]-x['scores'][k],2) for k in WEIGHTS}
        return dict(A=x,B=y,delta=delta,
                    preference={k:'tie' if abs(v)<2 else 'B' if v>0 else 'A'
                                for k,v in delta.items()})
    return dict(version=1,fps=a['fps'],frames=n,cuts=[a['cuts'],b['cuts']],
                overall=pair(0,n),segments=[pair(i,j) for i,j in zip(boundaries,boundaries[1:])])


def analyze(file):
    path=Path(file).resolve(strict=True)
    if not path.is_file() or path.suffix.lower() not in ('.mp4','.mov','.m4v'):
        raise ValueError('local MP4/MOV required')
    common=['-v','error','-protocol_whitelist','file','-f','mov']
    info=json.loads(subprocess.check_output(['ffprobe',*common,'-select_streams','v:0',
        '-show_entries','stream=width,height,avg_frame_rate,r_frame_rate','-of','json',str(path)],
        timeout=20))['streams'][0]
    fps=Fraction(info['avg_frame_rate'])
    if fps!=Fraction(info['r_frame_rate']) or info['width']*16!=info['height']*9:
        raise ValueError('expected upright 9:16 constant frame rate')
    cmd=['ffmpeg','-nostdin','-xerror',*common,'-noautorotate','-i',str(path),'-map','0:v:0',
         '-vf',f'scale={W}:{H}:flags=area','-fps_mode','passthrough','-pix_fmt','rgb24',
         '-f','rawvideo','pipe:1']
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as p:
        try:
            result=summarize(iter(lambda:p.stdout.read(W*H*3),b''),float(fps))
            if p.wait():
                raise ValueError('decoder failed')
            return result
        finally:
            if p.poll() is None:
                p.kill()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('a')
    parser.add_argument('b')
    args=parser.parse_args()
    print(json.dumps(compare_clips(analyze(args.a),analyze(args.b)),indent=2))
