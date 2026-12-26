"""Suggest light text surfaces. Advisory only. No auto-approval, translation or pixel writes."""
import numpy as np
from scipy import ndimage as ndi
from PIL import Image
import layout

class Index(tuple):
    """Keep RGB and verified local measurements alongside the historical 3-tuple."""
    def __new__(cls,gray,labels,objects,image):
        result=super().__new__(cls,(gray,labels,objects))
        result.rgb=np.asarray(image.convert('RGB'))
        result.recovered={}
        result.footprints={}
        return result

def identify(image):
    gray=np.asarray(image.convert('L'))
    labels,_=ndi.label(gray>=201)
    return Index(gray,labels,ndi.find_objects(labels),image)

def parts(info,label):
    gray,labels,objects=info
    y,x=objects[label-1]
    inside=labels[y,x]==label
    full=ndi.binary_fill_holes(inside)
    dark=full & ~inside & (gray[y,x]<152)
    return (x.start,y.start,x.stop,y.stop),full,dark

def propose(image,words,info=None):
    info=info or identify(image)
    gray,labels,objects=info
    h,w=gray.shape
    sizes=np.bincount(labels.ravel())
    hits=[]
    for index,(y,x) in enumerate(objects,1):
        if not max(70,h*w*.00008)<sizes[index]<.25*h*w or x.stop-x.start<w*.014:
            continue
        if sizes[index]<.28*(y.stop-y.start)*(x.stop-x.start):
            continue
        box,full,ink=parts(info,index)
        if not .02<ink.sum()/full.sum()<.42:
            continue
        blobs,_=ndi.label(ink,np.ones((3,3)))
        letters=[(sy,sx) for sy,sx in ndi.find_objects(blobs)
                 if 3<=sy.stop-sy.start<=max(28,h*.04) and 1<=sx.stop-sx.start<=max(40,w*.1)]
        if len(letters)<1:
            continue
        matched=[]
        for word in words:
            a,b,c,d=word['box']
            mx,my=(a+c)//2-x.start,(b+d)//2-y.start
            if 0<=mx<full.shape[1] and 0<=my<full.shape[0] and full[my,mx]:
                matched.append(word)
        if not matched and len(letters)<5:
            continue
        iy,ix=np.nonzero(ink)
        seed_y,seed_x=np.unravel_index(ndi.distance_transform_edt(
            np.pad(labels[y,x]==index,1))[1:-1,1:-1].argmax(),full.shape)
        bounds=[int(ix.min())+x.start,int(iy.min())+y.start,int(ix.max())+x.start+1,int(iy.max())+y.start+1]
        hits.append(dict(seed=[int(seed_x)+x.start,int(seed_y)+y.start],surface=list(box),ink=bounds,
                         pieces=len(letters),text=' '.join(m['text'] for m in matched),
                         low=sum(m['confidence']<75 for m in matched)))
    return hits

def restrict(info,a):
    """Intersect a human-assigned inset with the filled surface and its optional lobe clip."""
    if 'recovery' in a:
        import recovery
        entry=info.recovered.get(recovery.handle(a))
        if entry is None:
            raise ValueError('Recompute the source trace from the original')
        if a.get('auto_lobe'):
            (l,t,r,b),full=entry
            left,top,right,bottom=layout.rect(a['lobe'])
            own=np.zeros_like(full)
            own[max(0,top-t):max(0,bottom-t),max(0,left-l):max(0,right-l)]=True
            return (l,t,r,b),own & full
        return entry
    x,y=a['seed']
    gray,labels,objects=info
    if not (0<=x<gray.shape[1] and 0<=y<gray.shape[0]):
        raise ValueError('Seed outside canvas')
    idx=labels[y,x]
    if not idx:
        raise ValueError('Choose a light seed')
    (l,t,r,b),full,dark=parts(info,idx)
    if full.size>20000000:
        raise ValueError('Surface not isolated')
    own=full.copy()
    if 'lobe' in a:
        left,top,right,bottom=layout.rect(a['lobe'])
        if not (left<=x<right and top<=y<bottom):
            raise ValueError('Seed outside assigned lobe')
        own[:]=False
        own[max(0,top-t):max(0,bottom-t),max(0,left-l):max(0,right-l)]=True
        own&=full
    return [l,t,r,b],own
