"""Local visual genre and scene-role inference. Optional Latin heading OCR."""
from collections import Counter
from pathlib import Path
from statistics import mean
import json
import re
import shutil
import subprocess
import argparse

from .video_audit import analyze, segment, KEYS

# balance, clearance, contrast, palette, motion, continuity
PROFILES = {
    'opening_hook': (15,15,25,10,25,10),
    'live_action': (15,10,15,10,35,15),
    'brief_insert': (15,15,25,10,20,15),
    'graphic_reveal': (15,20,25,15,10,15),
    'brand_live': (20,20,20,10,15,15),
    'brand_hold': (20,25,25,15,5,10),
    'unknown': (16,17,17,16,17,17),
}


def heading(gray,w,h):
    # Locate the first bright line separated by negative space.
    ys=[i for i in range(h) if sum(v>205 for v in gray[i*w:(i+1)*w])>w*.027]
    if not ys:
        return '',0.
    top=bottom=ys[0]
    for i in ys[1:]:
        if i-bottom>max(4,h//70):
            break
        bottom=i
    if bottom-top<6 or bottom-top>h*.72:
        return '',0.
    xs=[j%w for j,v in enumerate(gray[top*w:(bottom+1)*w]) if v>205]
    left,right=min(xs),max(xs)
    width=(right-left+1)/w
    if not shutil.which('tesseract'):
        return '',width
    l,r=max(0,left-14),min(w,right+15)
    t,b=max(0,top-10),min(h,bottom+11)
    img=f'P5\n{r-l} {b-t}\n255\n'.encode()+b''.join(gray[i*w+l:i*w+r] for i in range(t,b))
    try:
        out=subprocess.run(['tesseract','stdin','stdout','-l','eng','--psm','7'],
                           input=img,capture_output=True,timeout=8,check=True)
        token=re.sub('[^A-Z0-9]','',out.stdout.decode(errors='ignore').upper())
        return (token if len(token)>=5 else ''),width
    except (OSError,subprocess.SubprocessError):
        return '',width


def cues(file,data):
    bounds=[0,*data['cuts'],len(data['rows'])]
    if len(bounds)>201:
        raise ValueError('limit to 200 shots per clip')
    spans=list(zip(bounds,bounds[1:]))
    selection='+'.join(f'eq(n\\,{(i+j)//2})' for i,j in spans)
    cmd=['ffmpeg','-nostdin','-v','error','-xerror','-protocol_whitelist','file',
         '-f','mov','-noautorotate','-i',str(Path(file).resolve(strict=True)),'-map','0:v:0',
         '-vf',f'select={selection},scale=720:1280:flags=area,crop=720:416:0:0',
         '-fps_mode','passthrough','-pix_fmt','rgb24','-f','rawvideo','pipe:1']
    w,h=720,416
    result=[]
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as p:
        try:
            for i,j in spans:
                raw=p.stdout.read(w*h*3)
                if len(raw)!=w*h*3:
                    raise ValueError('missing midpoint')
                gray=bytes((54*r+183*g+19*b)>>8 for r,g,b in zip(raw[::3],raw[1::3],raw[2::3]))
                word,width=heading(gray,w,h)
                border=[tuple(raw[k:k+3]) for y in range(0,h,8)
                        for x in (12,36,w-36,w-12) for k in [(y*w+x)*3]]
                colors=Counter(tuple(v//64 for v in pix) for pix in border if max(pix)-min(pix)>70)
                graphic=sum(v for _,v in colors.most_common(2))/len(border)
                changes=[row[1]*data['fps']/30 for row in data['rows'][max(i+1,(i+j)//2):j]]
                still=mean(v<.9 for v in changes) if changes else 0.
                result.append(dict(start=i,end=j,seconds=(j-i)/data['fps'],word=word,
                                   width=width,graphic=graphic,still=still))
            if p.stdout.read(1) or p.wait():
                raise ValueError('inconsistent midpoint decode')
        finally:
            if p.poll() is None:
                p.kill()
    return result


def classify(shots):
    if not shots:
        raise ValueError('no shots')
    last=shots[-1]
    token=last['word']
    prior=[s for s in shots[:-1] if token and s['word']==token]
    promo=(len(prior)>=2 and last['width']>=.42 and
           last['width']>=1.4*mean(s['width'] for s in prior))
    graphic=mean(s['graphic']>.65 for s in shots)
    if promo:
        genre='brand_promo'
    elif len(shots)>=2 and graphic>=.6:
        genre='graphic_short'
    elif len(shots)>=2 and mean(s['still']<.4 for s in shots)>=.7:
        genre='motion_short'
    else:
        genre='unknown'
    roles=[]
    for k,s in enumerate(shots):
        if k==len(shots)-1 and promo:
            role='brand_hold' if s['still']>=.65 else 'brand_live'
        elif s['seconds']<.25 or genre=='unknown':
            role='unknown'
        elif s['graphic']>.65:
            role='graphic_reveal'
        elif k==0 and s['seconds']<=4:
            role='opening_hook'
        elif s['seconds']<=1.1:
            role='brief_insert'
        elif s['still']<.65:
            role='live_action'
        else:
            role='unknown'
        roles.append(dict(**s,role=role,weights=PROFILES[role]))
    return dict(genre=genre,prior_matches=len(prior),shots=roles)


def inspect_clip(path):
    data=analyze(path)
    return data,classify(cues(path,data))


def rate(metrics,w):
    return sum(metrics[k]*v for k,v in zip(KEYS,w))/100


def compare(a,b):
    (da,ca),(db,cb)=a,b
    n=len(da['rows'])
    if n!=len(db['rows']) or da['fps']!=db['fps']:
        raise ValueError('align frame counts and fps')
    cuts=sorted({0,n,*da['cuts'],*db['cuts']})
    parts=[]
    for i,j in zip(cuts,cuts[1:]):
        shots=[next(s for s in c['shots'] if s['start']<=i<s['end']) for c in (ca,cb)]
        weights=[s['weights'] for s in shots]
        shared=[mean(pair) for pair in zip(*weights)]
        metrics=[segment(d,i,j)['metrics'] for d in (da,db)]
        scores={key:[rate(m,w) for m,w in zip(metrics,ws)] for key,ws in
                [('own',weights),('shared',[shared]*2),('as_A',[weights[0]]*2),('as_B',[weights[1]]*2)]}
        parts.append(dict(frames=[i,j],shared_weights=shared,scores=scores,metrics=metrics))
    total={k:[sum((p['frames'][1]-p['frames'][0])*p['scores'][k][side] for p in parts)/n
              for side in (0,1)] for k in parts[0]['scores']}
    def verdict(pair):
        x,y=pair
        return 'tie' if abs(x-y)<2 else 'A' if x>y else 'B'
    for p in parts:
        p['decision']=verdict(p['scores']['shared'])
    return dict(version=2,fps=da['fps'],clips=[ca,cb],parts=parts,total=total,
                decision=verdict(total['shared']))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('a')
    parser.add_argument('b')
    args=parser.parse_args()
    print(json.dumps(compare(inspect_clip(args.a),inspect_clip(args.b)),indent=2))
