"""Advisory detection of blank patches under truncated lettering in a photo."""
import numpy as np
from PIL import Image

def summed(mask):
    return np.pad(mask.cumsum(0,dtype=np.int32).cumsum(1,dtype=np.int32),((1,0),(1,0)))

def runs(line):
    return np.count_nonzero(line & ~np.r_[False,line[:-1]])

def suspects(image):
    # Work in a bounded space. No writable mask or repair is derived from a photo.
    w0,h0=image.size
    im=image.convert('RGB')
    im.thumbnail((1350,1550),Image.Resampling.LANCZOS if hasattr(Image,'Resampling') else Image.LANCZOS)
    w,h=im.size
    if min(w,h)<140:
        return []
    a=np.asarray(im)
    lum=np.asarray(im.convert('L'))
    dark=lum<147
    step=max(2,round(w/280))
    cap=max(7,round(w*.023))
    edge=max(5,round(w*.025))
    results=[]
    colors={'paper':(a.min(2)>204)&(np.ptp(a,axis=2)<38),
            'yellow':(a[:,:,0]>=195)&(a[:,:,1]>=161)&(a[:,:,2]<155)}
    ink=summed(dark)
    for color,mask in colors.items():
        if mask.mean()<.001:
            continue
        bg=summed(mask)
        for wf in (.134,.18,.218,.27,.32):
            width=round(wf*w)
            for hf in (.056,.072,.090,.118):
                height=round(hf*w)
                if not 1.12<=width/height<=5.7:
                    continue
                y=np.arange(cap,h-height-edge,step)[:,None]
                x=np.arange(step,w-width-step,step)[None,:]
                def fraction(table,lo,hi):
                    return (table[y+hi,x+width]-table[y+hi,x]-table[y+lo,x+width]+table[y+lo,x])/(width*(hi-lo))
                fill=fraction(bg,0,height)
                above=fraction(ink,-cap,0)
                below=fraction(bg,height,height+edge)
                ids=np.nonzero((fill>.992)&(above>.02)&(above<.35)&(below<.89)&
                               (fraction(bg,-cap,0)>.53)&(fraction(ink,0,height)<.0006))
                # Score only a few of the best windows for each size.
                best=np.argsort((above[ids]-.1*below[ids]+fill[ids]))[::-1][:100]
                for n in best:
                    l,t=int(x[0,ids[1][n]]),int(y[ids[0][n],0])
                    r,b=l+width,t+height
                    letters=dark[t-cap:t,l:r]
                    # A hard cutoff through a row of letters needs multiple disconnected
                    # traces ending at almost the same height, not just a border.
                    depths=np.count_nonzero(letters,axis=1)
                    rows=np.flatnonzero(depths>=max(3,.045*width))
                    if not rows.size or cap-rows[-1]>step+3:
                        continue
                    ending=letters[rows[-1]]
                    if runs(ending)<3 or ending.mean()>.66:
                        continue
                    columns=letters[max(0,rows[-1]-cap//2):].any(0)
                    if columns.mean()<.12 or columns.mean()>.95 or runs(columns)<2:
                        continue
                    side=min(mask[t:b,max(0,l-edge):l].mean(),mask[t:b,r:r+edge].mean())
                    if side>.95:
                        continue
                    # A smooth digital margin often follows a complete line.
                    # Require a strong cut, or real local tonal variation as on a photo.
                    if ending.mean()<.19:
                        center=lum[t+height//8:b-height//8:3,l+width//8:r-width//8:3]
                        if np.ptp(np.percentile(center,[5,95]))<5:
                            continue
                    if depths.max()<width*.13:
                        continue
                    score=width*height*(1.5-.44*side-.4*below[ids][n]+min(10,runs(ending))*.055)
                    results.append((score,(l,t,r,b),color))
    out=[]
    for score,(l,t,r,b),color in sorted(results,reverse=True):
        if any(min(r,X)>max(l,x)-step and min(b,Y)>max(t,y)-step for (x,y,X,Y),c in out):
            continue
        out.append(((l,t,r,b),color))
        if len(out)>=12:
            break
    return [dict(code='possible_partial_cover',background=c,box=[round(l*w0/w),round(t*h0/h),
                 round(r*w0/w),round(b*h0/h)]) for (l,t,r,b),c in out]
