"""Second pass for a confirmed flat hint. Extract enclosed components, never a rectangle."""
import numpy as np
from scipy import ndimage as ndi
import layout

def observed(info,a,panel,key):
    gray,labels,objects=info
    h,w=gray.shape
    x,y,r,b=layout.rect(a['box'])
    sx,sy=a['seed']
    sid=int(labels[sy,sx])
    ys,xs=objects[sid-1]
    # When a gap leads to the white page margin, re-evaluate connectivity
    # in a padded field. Do not close or paint a gap in the source itself.
    pad=max(24,min(95,round(.035*w)))
    large=(ys.stop-ys.start>.93*h or (ys.stop-ys.start)*(xs.stop-xs.start)>6*(r-x)*(b-y))
    l,t,u,v=xs.start,ys.start,xs.stop,ys.stop
    if large:
        l,t,u,v=max(l,x-pad),max(t,y-pad),min(u,r+pad),min(v,b+pad)
    if (u-l)*(v-t)>12_000_000:
        raise ValueError(key+' region too large to isolate')
    raw=labels[t:v,l:u]==sid
    if large:
        cc,_=ndi.label(raw)
        raw=cc==cc[sy-t,sx-l]
    body=ndi.binary_fill_holes(raw)
    original_body=body.copy()
    if 'lobe' in a:
        L,T,R,B=layout.rect(a['lobe'])
        if not (L<=sx<R and T<=sy<B):
            raise ValueError(key+' seed outside assigned lobe')
        body[:]=False
        body[max(0,T-t):max(0,B-t),max(0,L-l):max(0,R-l)]=True
        body&=original_body
    roi=np.s_[max(0,y-t):b-t,max(0,x-l):r-l]
    inside=body[roi]
    if inside.sum()<.30*(b-y)*(r-x):
        raise ValueError(key+' not enough paper in local hint')
    # A whole-page white sheet alone is not evidence of a balloon.
    if large and body.mean()>.965 and body.shape[0]>b-y+pad and body.shape[1]>r-x+pad:
        raise ValueError(key+' no identified edges around paper')
    bounds=(l,t,u,v)
    rgb=info.rgb[t:v,l:u]
    bg=np.median(rgb[roi][inside & raw[roi]],axis=0)
    if not np.isfinite(bg).all():
        raise ValueError(key+' missing paper reference')
    dark=body & (gray[t:v,l:u]<152)
    labs,n=ndi.label(dark,structure=np.ones((3,3)))
    members=np.zeros(n+1,bool)
    members[np.unique(labs[roi])]=True
    members[0]=False
    if not members.any():
        raise ValueError(key+' no enclosed letters in hint')
    # Complete clipped letter components. Join a nearby *whole* glyph only
    # along the same baseline. Never include a disconnected adjacent row.
    rects=ndi.find_objects(labs)
    heights=[s.stop-s.start for i,(s,z) in enumerate(rects,1) if members[i] and s.stop-s.start>=4]
    if len(heights)<3 or len(rects)>4000:
        raise ValueError(key+' too few reliable character shapes or excessive detail')
    unit=float(np.median(heights))
    limit=max(5,min(round(w*.055),round(unit*4.8)))
    for _ in range(3):
        additions=[]
        for i,(s,z) in enumerate(rects,1):
            if members[i] or max(x-l-z.start,y-t-s.start,z.stop+l-r,s.stop+t-b)>limit:
                continue
            if s.stop-s.start>unit*1.65 or z.stop-z.start>unit*2.25:
                continue
            for k,(p,q) in enumerate(rects,1):
                if not members[k]:
                    continue
                gap=max(z.start-q.stop,q.start-z.stop,0)
                overlap=min(s.stop,p.stop)-max(s.start,p.start)
                if gap<=unit*.45 and overlap>=min(s.stop-s.start,p.stop-p.start)*.52:
                    additions.append(i)
                    break
        if not additions:
            break
        members[additions]=True
    # A broken outline can become a thin curved hole in a leaking surface.
    # Never erase such a stroke. Retain it for inspection in the coverage check.
    counts=np.bincount(labs.ravel())
    for i,(s,z) in enumerate(rects,1):
        if not members[i]:
            continue
        ht,wd=s.stop-s.start,z.stop-z.start
        if (max(ht,wd)>unit*1.6 and counts[i]<ht*wd*.115):
            members[i]=False
    # Connect faint fragments only for recognizing the contour. A thin
    # line can be fragmented at the text threshold and appear to be periods.
    contour_labels,_=ndi.label(body & (gray[t:v,l:u]<190),structure=np.ones((3,3)))
    contour_count=np.bincount(contour_labels.ravel())
    for i,(s,z) in enumerate(ndi.find_objects(contour_labels),1):
        ht,wd=s.stop-s.start,z.stop-z.start
        if max(ht,wd)>unit*2 and contour_count[i]<ht*wd*.105:
            members[np.unique(labs[s,z][contour_labels[s,z]==i])]=False
    # Tiny disconnected dots near the border of the hint may be part of the
    # artwork. Require spatial support by a text cluster before removing them.
    strong=members & (counts>max(4,.14*unit**2))
    if not strong.any():
        raise ValueError(key+' no strong letter group')
    distance=ndi.distance_transform_edt(~strong[labs])
    for i,(s,z) in enumerate(rects,1):
        if not members[i]:
            continue
        away=distance[s,z][labs[s,z]==i].min()
        radius=max(3,round(.72*unit))
        near=np.s_[max(0,s.start-radius):s.stop+radius,max(0,z.start-radius):z.stop+radius]
        neighbors=labs[near]
        supported=(members[neighbors] & (neighbors!=i)).any()
        if away>2.1*unit or (counts[i]<unit*.55 and away>unit*1.65) or (away>unit*1.16 and not supported):
            members[i]=False
    selected=members[labs]
    # Also isolate single, distant shapes which have no adjoining letters.
    # They stay in the full dark inventory, including possible punctuation.
    for i,(s,z) in enumerate(rects,1):
        if members[i] and (z.start+l<x or s.start+t<y or z.stop+l>r or s.stop+t>b):
            radius=max(4,round(unit*1.2))
            box=np.s_[max(0,s.start-radius):s.stop+radius,max(0,z.start-radius):z.stop+radius]
            if not (selected[box] & (labs[box]!=i)).any():
                members[i]=False
    selected=members[labs]
    if not selected.any():
        raise ValueError(key+' no isolated word group')
    yy,xx=np.nonzero(selected)
    if max(x-l-xx.min(),y-t-yy.min(),xx.max()+l+1-r,yy.max()+t+1-b)>limit:
        raise ValueError(key+' excessive source overhang')
    if any((s.stop-s.start>max(3*unit,(b-y)*.85) or z.stop-z.start>max(unit*5,(r-x)*.8))
           for i,(s,z) in enumerate(rects,1) if members[i]):
        raise ValueError(key+' possible border attached to text')
    if (selected & ~ndi.binary_erosion(body)).any():
        raise ValueError(key+' glyph cut at surface limit')
    # Exclude other ink and its margin, leaving all of it visible to the
    # independent coverage check. Reject touching strokes, even in other words.
    others=dark & ~selected
    if (ndi.binary_dilation(others,iterations=2)&selected).any():
        raise ValueError(key+' unresolved adjacent strokes')
    body &= ~ndi.binary_dilation(others,iterations=1)
    # A weak rim on a border far from any letter cannot be source ink.
    remote=~ndi.binary_dilation(selected,iterations=3)
    shade=(gray[t:v,l:u]<190)&remote
    body &= ~(shade & ~ndi.binary_erosion(body,iterations=2))
    # Preserve off-colour artwork leaking around an edge. Flood only from
    # outside and never remove a selected pixel or use it as a colour sample.
    diff=rgb.astype(np.int16)-np.rint(bg).astype(np.int16)
    spread=np.max(np.abs(diff),2)
    paper=body & ~dark
    yellow=bg[0]>217 and bg[1]>210 and bg[2]<180
    off=spread>36
    if yellow:
        off=(np.abs(diff[:,:,:2]).max(2)>36) | (np.abs(diff[:,:,2])>75)
    near=ndi.binary_dilation(selected,iterations=2)
    edge=paper & off & ~near
    border=~ndi.binary_erosion(body,iterations=3)
    foreign=ndi.binary_propagation(border&edge,mask=edge,structure=np.ones((3,3)))
    body&=~foreign
    if (selected&~body).any():
        raise ValueError(key+' ambiguous mark')
    # The bounded measurement still records all dark holes. Any missed text
    # is checked against all erased and deliberately preserved items at once.
    return bounds,body,selected,original_body,large

def recover(info,a,panel,key,reason):
    import compose,tracefit
    (l,t,u,v),body,selected,all_body,bounded=observed(info,a,panel,key)
    if tracefit.narrow_join(all_body if 'lobe' not in a else body,selected):
        raise ValueError(key+' possible joined replies')
    x,y,r,b=layout.rect(a['box'])
    yy,xx=np.nonzero(selected)
    X,Y,R,B=max(0,int(xx.min())-3),max(0,int(yy.min())-3),min(u-l,int(xx.max())+4),min(v-t,int(yy.max())+4)
    # Bold lettering may dominate the initial three-pixel sample. Increase
    # paper sampling within the same field only. Never expand the erasure mask.
    if selected.sum()>.26*(R-X)*(B-Y):
        room=min(round(info[0].shape[1]*.018),round((int(yy.max())-int(yy.min())+1)*.22))
        pad=max(0,room-3)
        widened=(max(0,X-pad,x-l),max(0,Y-pad,y-t),min(u-l,R+pad,r-l),min(v-t,B+pad,b-t))
        wx,wy,wr,wb=widened
        new=[min(X,wx),min(Y,wy),max(R,wr),max(B,wb)]
        if layout.contains(layout.interior(panel),panel,[new[0]+l,new[1]+t,new[2]+l,new[3]+t]):
            X,Y,R,B=new
    src=[X+l,Y+t,R+l,B+t]
    if not layout.contains(layout.interior(panel),panel,src):
        raise ValueError(key+' source margin crosses panel')
    # Keep remote border greys out of the source margin. Never cut a dark
    # component or any antialias pixel connected to the measured lettering.
    frame=np.zeros_like(body)
    frame[Y:B,X:R]=True
    fringe=frame & ~ndi.binary_erosion(frame) & (info[0][t:v,l:u]<190)
    body &= ~(fringe & ~ndi.binary_dilation(selected,iterations=3))
    area=body[Y:B,X:R]
    ink,bg=compose.glyphs(info.rgb[Y+t:B+t,X+l:R+l],area,key,True)
    if (selected[Y:B,X:R]&~ink).any():
        raise ValueError(key+' dark strokes not fully recovered')
    clip=[max(l,x),max(t,y),min(u,r),min(v,b)]
    tx,ty,tr,tb=clip
    local=body[ty-t:tb-t,tx-l:tr-l]
    if local.mean()<.30:
        raise ValueError(key+' narrow target')
    handle=(key,tuple(a['seed']),tuple(a['box']))
    info.recovered[handle]=((l,t,u,v),body)
    if bounded:
        info.footprints[handle]=((l,t,u,v),all_body & (info[0][t:v,l:u]<152))
    a.update(recovery=dict(reason=reason,field=[l,t,u,v],hint=list(a['box']),key=key,
                           bounded=bool(bounded),ink_pixels=int(ink.sum())))
    tracefit.finish(a,clip,local,src)

def handle(a):
    detail=a['recovery']
    return detail['key'],tuple(a['seed']),tuple(detail['hint'])
