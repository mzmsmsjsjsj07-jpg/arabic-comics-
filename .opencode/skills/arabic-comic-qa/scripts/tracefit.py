"""Constrain layout to an observed flat source. No page-specific coordinates."""
import numpy as np
from scipy import ndimage as ndi
import layout, surfaces


def traced(a):
    return a.get('shape')=='trace'


def narrow_join(surface,ink):
    """Look for a narrow connector between two independently inked bodies."""
    for axis in (0,1):
        widths=surface.sum(axis=axis)
        marks=ink.sum(axis=axis)
        if len(widths)<24 or marks.sum()<24:
            continue
        before=np.maximum.accumulate(widths)
        after=np.maximum.accumulate(widths[::-1])[::-1]
        seen=np.cumsum(marks)
        limit=max(10,marks.sum()*.035)
        neck=(widths*3<np.minimum(before,after)) & (seen>=limit) & (marks.sum()-seen>=limit)
        if (neck[:-1]&neck[1:]).any():
            return True
    return False


def strict(info,a,panel,key):
    """Derive a scan-line mask from a checked hint. Keep source and print in one lobe."""
    gray,labels,objects=info
    h,w=gray.shape
    x,y,r,b=layout.rect(a['box'])
    if r>w or b>h or not layout.contains(layout.interior(panel),panel,a['box']):
        raise ValueError(key+' hint outside panel')
    if a.get('flat') is not True or a.get('on_art') or a.get('kind') not in ('bubble','balloon','thought','caption'):
        raise ValueError(key+' trace requires confirmed flat balloon or caption')
    if 'source_box' in a or 'source_shape' in a:
        raise ValueError(key+' trace owns the source footprint')
    hint=labels[y:b,x:r]
    if 'seed' not in a:
        counts=np.bincount(hint.ravel())
        counts[0]=0
        idx=counts.argmax()
        if counts[idx]<.28*hint.size or np.count_nonzero(counts>.2*hint.size)>1:
            raise ValueError(key+' ambiguous surface, verify split or supply seed')
        dist=ndi.distance_transform_edt(np.pad(hint==idx,1))
        iy,ix=np.unravel_index(dist.argmax(),dist.shape)
        a['seed']=[int(ix)+x-1,int(iy)+y-1]
    sx,sy=a['seed']
    if not (x<=sx<r and y<=sy<b) or not labels[sy,sx]:
        raise ValueError(key+' choose a light seed in the hint')
    sid=labels[sy,sx]
    if objects[sid-1][0].stop-objects[sid-1][0].start>h*.93:
        raise ValueError(key+' open surface, use a verified polygon or art masks')
    (l,t,u,v),own=surfaces.restrict(info,a)
    # Remove margin pixels only for fitting. Cleanup still needs the original glyph edges.
    clip=[max(x,l),max(y,t),min(r,u),min(b,v)]
    X,Y,R,B=clip
    if R<=X or B<=Y:
        raise ValueError(key+' no assigned surface')
    local=own[Y-t:B-t,X-l:R-l]
    if local.mean()<.30:
        raise ValueError(key+' hint misses the assigned surface')
    # Permit only enclosed dark components intersecting this hint. Include their
    # antialiasing margins, but never grow through a separator or into another lobe.
    hole=(gray[t:v,l:u]<152)&own
    cc,num=ndi.label(hole,np.ones((3,3)))
    ids=np.unique(cc[Y-t:B-t,X-l:R-l])
    keep=np.zeros(num+1,bool)
    keep[ids]=True
    keep[0]=False
    ink=keep[cc]
    if not ink.any():
        raise ValueError(key+' no enclosed source ink')
    if narrow_join(own,ink):
        raise ValueError(key+' possible joined replies, inspect tails and assign separate lobes')
    yy,xx=np.nonzero(ink)
    limit=max(5,round(w*.01))
    left,top,right,bottom=int(xx.min()+l),int(yy.min()+t),int(xx.max()+l+1),int(yy.max()+t+1)
    if max(x-left,y-top,right-r,bottom-b)>limit:
        raise ValueError(key+' source exceeds hint, check neighbouring reply')
    # Short bold words need enough neighbouring paper to estimate the colour.
    # For paragraphs, keeping the margin narrow avoids unrelated border pixels.
    dense=ink.sum()>.26*(right-left+6)*(bottom-top+6)
    margin=max(4,min(round((bottom-top)*.22),round(w*.018))) if dense else 3
    src=[max(l,min(left-3,max(x,left-margin))),max(t,min(top-3,max(y,top-margin))),
         min(u,max(right+3,min(r,right+margin))),min(v,max(bottom+3,min(b,bottom+margin)))]
    if (hole & ~ink)[src[1]-t:src[3]-t,src[0]-l:src[2]-l].any():
        raise ValueError(key+' source margin contains another mark, verify lobe')
    if not layout.contains(layout.interior(panel),panel,src):
        raise ValueError(key+' source margin crosses panel')
    # Fit on the interior, without any tail-only rows. Reuse the resulting
    # shape for planning, true ink bounds, composition and the final audit.
    finish(a,clip,local,src)

def finish(a,clip,local,src):
    X,Y,R,B=clip
    rows=[]
    for band in local:
        edges=np.flatnonzero(np.diff(np.r_[False,band,False]))
        spans=[(int(i),int(j)) for i,j in edges.reshape(-1,2) if j-i>=max(3,(R-X)*.32)]
        rows.append(list(max(spans,key=lambda z:z[1]-z[0])) if spans else [])
    a.update(shape={'runs':rows},box=clip,source_box=src,source_shape='inscribed',traced=True)
    a['pad']=max(2,a.get('pad',2))


def trace(info,a,panel,key):
    import compose,recovery
    work=dict(a)
    if 'recovery' in a or a.get('traced') or 'auto_lobe' in a:
        raise ValueError('Do not supply a precomputed trace')
    try:
        strict(info,work,panel,key)
        if hasattr(info,'rgb'):
            (l,t,u,v),body=surfaces.restrict(info,work)
            X,Y,R,B=work['source_box']
            compose.glyphs(info.rgb[Y:B,X:R],body[Y-t:B-t,X-l:R-l],key,True)
    except ValueError as exc:
        reason=str(exc)
        retry=('open surface','source margin contains another mark','source exceeds hint',
               'coloured marks need inspection','yellow background has other colours',
               'ink touches limit','coloured foreground needs masks')
        if not hasattr(info,'rgb') or 'seed' not in work or not any(reason.startswith(key+' '+s) for s in retry):
            raise
        trial=dict(a,seed=work['seed'])
        try:
            recovery.recover(info,trial,panel,key,reason)
        except ValueError as why:
            raise ValueError(reason+' / local: '+str(why)) from why
        work=trial
    a.update(work)

def prepare(doc,im):
    row=doc['inventory'][0]
    info=None
    active={r['id'] for r in doc['pages'][0]['regions'] if r.get('action','translate')=='translate'}
    for key,a in row['anchors'].items():
        if key in active and traced(a):
            if info is None:
                info=surfaces.identify(im)
            trace(info,a,row['panels'][a['panel']],key)
    if info is not None:
        partition(info,row['anchors'],active)
    return info

def partition(info,anchors,active):
    """Only infer clips from separate inventory entries, never split one translation."""
    groups={}
    for k in sorted(active):
        a=anchors[k]
        if 'seed' in a:
            groups.setdefault(group(info,a),[]).append(a)
    for sid,items in groups.items():
        if len(items)<2 or isinstance(sid,tuple) or any(not a.get('traced') or 'lobe' in a for a in items):
            continue
        clips=[]
        for a in items:
            x,y,r,b=a['box']
            l,t,u,v=a['source_box']
            clips.append([min(x,l),min(y,t),max(r,u),max(b,v)])
        if any(layout.overlap(c,d) for i,c in enumerate(clips) for d in clips[:i]):
            continue
        for a,c in zip(items,clips):
            a.update(lobe=c,auto_lobe=True)


def group(info,a):
    import recovery
    x,y=a['seed']
    if a.get('recovery',{}).get('bounded'):
        h=recovery.handle(a)
        if h not in info.footprints:
            raise ValueError('Missing local coverage inventory')
        return h
    return int(info[1][y,x])

def check_coverage(info,groups,removed,retained):
    """Inspect dark holes in the ENTIRE shared surface, including gaps between lobes."""
    for sid,keys in groups.items():
        if isinstance(sid,tuple):
            (l,t,r,b),dark=info.footprints[sid]
        else:
            (l,t,r,b),_,dark=surfaces.parts(info,sid)
        gap=dark & ~removed[t:b,l:r] & ~retained[t:b,l:r]
        if gap.sum()>=4:
            y,x=np.nonzero(gap)
            bounds=[int(x.min()+l),int(y.min()+t),int(x.max()+l+1),int(y.max()+t+1)]
            raise ValueError('Unassigned source ink or omitted reply '+','.join(keys)+' '+str(bounds))

def inspection_points(row):
    """Small, explicit checklist for the reviewer. Coordinates are in source pixels."""
    points={}
    for key,a in row['anchors'].items():
        flags={}
        if a.get('traced') and 'recovery' in a:
            d=a['recovery']
            flags['local_retry']=d['reason']
            if d['bounded']:
                flags['look_beyond_field_for_replies']=d['field']
        if a.get('auto_lobe'):
            flags['check_speaker_and_division']=a['lobe']
        if flags:
            points[key]=flags
    return points
