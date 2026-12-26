"""Read-only page layout planner. All coordinates in native page pixels."""
import argparse
from functools import lru_cache
import json
from math import ceil
from pathlib import Path
import sys
import numpy as np


def rect(v):
    if not (isinstance(v,(list,tuple)) and len(v)==4 and all(type(i) is int for i in v)
            and 0<=v[0]<v[2] and 0<=v[1]<v[3]):
        raise ValueError('Expected [left,top,right,bottom] with positive area')
    return tuple(v)


def overlap(a,b):
    return a[0]<b[2] and a[1]<b[3] and b[0]<a[2] and b[1]<a[3]


def interior(anchor, reserved=()):
    x,y,r,b = rect(anchor['box'])
    w,h = r-x,b-y
    if w*h > 20000000:
        raise ValueError('Use the individual lettering area, not an entire large page')
    shape = anchor.get('shape')
    if shape == 'inscribed':
        ok = np.ones((h,w),dtype=bool)
    elif isinstance(shape,dict) and 'runs' in shape:
        rows=shape['runs']
        if len(rows)!=h:
            raise ValueError('Wrong trace height')
        ok=np.zeros((h,w),dtype=bool)
        for i,span in enumerate(rows):
            if span==[]:
                continue
            a,z=span
            if type(a)!=int or type(z)!=int or not 0<=a<z<=w:
                raise ValueError('Invalid trace span')
            ok[i,a:z]=True
    elif shape == 'ellipse':
        xx = np.abs(np.arange(w)+.5-w/2)+.5
        yy = np.abs(np.arange(h)+.5-h/2)+.5
        ok = (xx/(w/2))**2 + (yy[:,None]/(h/2))**2 <= 1
    elif isinstance(shape,list) and len(shape)>=3:
        for pt in shape:
            if (len(pt)!=2 or not all(type(k) is int for k in pt)
                    or not (x<=pt[0]<=r and y<=pt[1]<=b)):
                raise ValueError('Polygon vertices must be absolute pixels inside box')
        # Even-odd scanline fill for a simple polygon, tested at pixel centers.
        ok = np.zeros((h,w),dtype=bool)
        for (u,v),(p,q) in zip(shape,shape[1:]+shape[:1]):
            if v==q:
                continue
            for row in range(min(v,q),max(v,q)):
                cut = u+(row+.5-v)*(p-u)/(q-v)
                ok[row-y,:max(0,ceil(cut-x-.5))] ^= True
    else:
        raise ValueError('Use ellipse, inscribed or the traced polygon as shape')
    for obstacle in list(anchor.get('exclude',[]))+list(reserved):
        left,top,right,bottom=rect(obstacle)
        if overlap((x,y,r,b),obstacle):
            ok[max(0,top-y):bottom-y,max(0,left-x):right-x]=False
    pad=anchor.get('pad',0)
    if type(pad) is not int or pad<0:
        raise ValueError('pad must be a nonnegative integer')
    if pad:
        if 2*pad >= min(w,h):
            ok[:]=False
        else:
            # Square inward margin around edges and protected rectangles.
            for axis in (0,1):
                t=np.moveaxis(ok,axis,0)
                z=np.pad(t,((pad+1,pad),(0,0)),constant_values=False).cumsum(axis=0,dtype=np.int32)
                ok=np.moveaxis((z[2*pad+1:]-z[:-2*pad-1])==2*pad+1,0,axis)
    return ok


def contains(allowed,anchor,line):
    x,y,r,b=rect(anchor['box'])
    l,t,u,v=rect(line)
    return x<=l and y<=t and u<=r and v<=b and bool(allowed[t-y:v-y,l-x:u-x].all())


def intervals(allowed, top, bottom):
    free=allowed[top:bottom].all(axis=0)
    starts=np.flatnonzero(free & ~np.r_[False,free[:-1]])
    ends=np.flatnonzero(free & ~np.r_[free[1:],False])+1
    return [(int(a),int(b)) for a,b in zip(starts,ends)]


def plan_one(item, font_file, reserved):
    from PIL import ImageFont, features
    if not features.check('raqm'):
        raise ValueError('Use a shaping-capable renderer with RAQM')
    allowed=interior(item,reserved)
    X,Y,R,B=rect(item['box'])
    h,w=allowed.shape
    text=item['text'].strip()
    words=[p for p in text.replace('\t',' ').split(' ') if p]
    n=len(words)
    if not n or n>120 or len(text)>1600 or '\n' in text or '\r' in text:
        raise ValueError('Supply a single short paragraph per ID')
    lo,hi=item['minimum'],item['maximum']
    gap,stroke=item.get('gap',3),item.get('stroke',0)
    if not (0<lo<=hi<=2048 and gap>=0 and stroke>=0):
        raise ValueError('Invalid font range, gap or stroke')
    active=np.flatnonzero(allowed.any(axis=1))
    if not active.size:
        return None
    sy,ey=int(active[0]),int(active[-1])+1
    for size in range(hi,lo-1,-1):
        font=ImageFont.truetype(str(font_file),size,layout_engine=ImageFont.Layout.RAQM)
        @lru_cache(None)
        def measure(i,j):
            line=' '.join(words[i:j])
            return line,font.getbbox(line,anchor='ls',language='ar',direction='rtl',stroke_width=stroke)
        _,(_,top,_,bottom)=measure(0,n)
        height=bottom-top
        if height<=0:
            continue
        # Search centered bands first. All rows in a band must have room.
        max_rows=min(n,(ey-sy+gap)//(height+gap))
        if max_rows<1:
            continue
        for count in range(1,max_rows+1):
            spare=ey-sy-(height+gap)*count+gap
            pick=None
            for shift in dict.fromkeys([spare//2,spare//4,spare*3//4,0,spare]):
                best={0:(0.,[])}
                for row in range(count):
                    start=sy+shift+row*(height+gap)
                    spans=intervals(allowed,start,start+height)
                    following={}
                    for i,(score,path) in best.items():
                        last=n-(count-row-1)
                        for j in range(n if row==count-1 else i+1,last+1):
                            line,(l,t,r,b)=measure(i,j)
                            width=r-l
                            if width>w:
                                break
                            if t<top or b>bottom or width<=0 or b<=t:
                                continue
                            for a,z in spans:
                                room=z-a
                                if width>room:
                                    continue
                                left=(a+z-width)//2
                                penalty=((room-width)/room)**2 + 2.5*((a+z-w)/w)**2
                                if j<n and words[j-1] in ('هل','لم','لن','في','لا','من','يا','إلى','على','عن'):
                                    penalty+=.45
                                if j==n and i and j==i+1 and width<room*.35:
                                    penalty+=.6
                                cost=score+penalty
                                if j in following and following[j][0]<=cost:
                                    continue
                                baseline=Y+start-top
                                origin=[X+left-l,baseline]
                                box=[X+left,baseline+t,X+left+width,baseline+b]
                                following[j]=(cost,path+[(line,box,origin)])
                    best=following
                    if not best:
                        break
                if n in best:
                    lines,boxes,origins=map(list,zip(*best[n][1]))
                    if not all(contains(allowed,item,box) for box in boxes):
                        raise ValueError('Measured layout outside allowed surface')
                    score=best[n][0]+(8.0 if isinstance(item.get('shape'),dict) else .5)*count*((shift-spare/2)/h)**2
                    if pick is None or score<pick[0]:
                        pick=(score,dict(id=item['id'],font_px=size,lines=lines,boxes=boxes,
                                       origins=origins,anchor='ls',direction='rtl',language='ar',
                                       stroke_width=stroke))
            if pick is not None:
                return pick[1]
    return None


def plan(doc,folder):
    items=doc['items']
    if not isinstance(items,list) or not items:
        raise ValueError('Expected nonempty items')
    reserved=list(doc.get('reserved',[]))
    results,issues=[],[]
    seen=set()
    # Fixed labels take precedence even when later in reading order.
    for item in items:
        name=item['id']
        if not isinstance(name,str) or not name.strip() or name in seen:
            raise ValueError('Each text block needs a unique, nonempty ID')
        seen.add(name)
        if 'fixed' in item:
            if not item['fixed']:
                raise ValueError('Empty fixed block')
            allowed=interior(item)
            for i,raw in enumerate(item['fixed'],1):
                box=rect(raw)
                if not contains(allowed,item,box):
                    issues.append(dict(id=name,line=i,code='outside_shape'))
                if any(overlap(box,other) for other in reserved):
                    issues.append(dict(id=name,line=i,code='collision'))
                reserved.append(box)
    for item in items:
        if 'fixed' in item:
            continue
        font=folder/(item.get('font_file') or doc['font_file'])
        candidate=plan_one(item,font,reserved)
        if candidate is None and item.get('gap',3)>2 and ' ' in item['text']:
            # Retry just this block. Keep the original reserved area, padding and font minimum.
            candidate=plan_one(dict(item,gap=2),font,reserved)
            if candidate:
                candidate['repair']='reflow_gap_2'
        if candidate is None:
            issues.append(dict(id=item['id'],code='no_safe_fit'))
        else:
            results.append(candidate)
            reserved.extend(candidate['boxes'])
    return dict(fits=not issues,issues=issues,planned=results)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('request',type=Path)
    p=parser.parse_args().request
    try:
        result=plan(json.loads(p.read_text(encoding='utf-8-sig')),p.resolve().parent)
    except (ValueError,TypeError,KeyError,OSError,AttributeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return int(not result['fits'])


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
