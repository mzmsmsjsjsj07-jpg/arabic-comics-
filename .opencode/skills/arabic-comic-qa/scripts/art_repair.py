"""Conservative restoration of explicitly masked type over a smooth, measured background."""
import numpy as np
from scipy import ndimage as ndi
from artguard import mask_issue

def smooth(original,source,protect,areas):
    try:
        return _fit(original,source,protect,areas)
    except ValueError as exc:
        if 'texture or contours' not in str(exc) and 'colour gradient' not in str(exc):
            raise
        # One retry on independent stroke clusters. No smoothing across boundaries.
        try:
            return _fit(original,source,protect,areas,split=True)
        except ValueError as retry:
            raise ValueError(str(exc)+' / local retry: '+str(retry)) from retry

def _fit(original,source,protect,areas,split=False,local=False):
    """Fit a colour plane per zone. Never interpolate across artwork or touch the ring."""
    result=original.copy()
    for key,(l,t,r,b) in areas:
        def reject(reason):
            raise ValueError(key+' '+reason+'; provide an inspected art_clean baseline')
        region=np.s_[t:b,l:r]
        ink=source[region]
        safe=protect[region]
        rgb=original[region]
        if mask_issue(ink) or ink.mean()>.32 or (not local and not safe.any()):
            reject('verify separate stroke and protection masks')
        if ink.size>6_000_000 or ink.sum()>500_000:
            reject('work in a smaller art zone')
        if ink[:4].any() or ink[-4:].any() or ink[:,:4].any() or ink[:,-4:].any():
            reject('source strokes near zone edge')
        ring=ndi.binary_dilation(ink,iterations=4)&~ink
        if (safe & (ring|ink)).any() or ring.sum()<40:
            reject('too near a protected detail')
        if ndi.distance_transform_edt(ink).max()>max(6,min(14,min(ink.shape)*.075)):
            reject('mask is too thick for lettering')
        ids,n=ndi.label(ink,np.ones((3,3)))
        if n>1500:
            reject('uncertain mask')
        def samples(mask):
            y,x=np.nonzero(mask)
            return np.column_stack((x,y,np.ones(y.size)))
        if split:
            clusters,k=ndi.label(ndi.binary_dilation(ink,iterations=6),np.ones((3,3)))
            if 1<k<=48:
                if any(ys.stop-ys.start<10 or xs.stop-xs.start<10 for ys,xs in ndi.find_objects(clusters)):
                    reject('tiny uncertain stroke cluster')
                for ys,xs in ndi.find_objects(clusters):
                    y0,y1=ys.start,ys.stop
                    x0,x1=xs.start,xs.stop
                    window=np.s_[ys,xs]
                    # Fall back to review if cluster bounding boxes cannot be partitioned.
                    if np.unique(clusters[window][ink[window]]).size!=1:
                        reject('overlapping stroke clusters')
                    piece=_fit(rgb[window],ink[window],safe[window],[(key,[0,0,x1-x0,y1-y0])],local=True)
                    result[region][window][ink[window]]=piece[ink[window]]
                continue
        ring_xy=samples(ring)
        params,_,rank,_=np.linalg.lstsq(ring_xy,rgb[ring],rcond=None)
        if rank!=3 or np.max(np.abs(params[:2]))>1.3:
            reject('unreliable colour gradient')
        residual=np.abs(ring_xy@params-rgb[ring]).max(axis=1)
        if residual.max()>15 or np.percentile(residual,95)>5:
            reject('texture or contours in reference ring')
        fit=samples(ink)@params
        if fit.min()<-1 or fit.max()>256:
            reject('extrapolation outside local colour range')
        error=np.max(np.abs(fit-rgb[ink]),axis=1)
        marked=np.zeros(ink.shape,bool)
        marked[ink]=error>=42
        strong=np.bincount(ids[marked],minlength=n+1)[1:]
        total=np.bincount(ids[ink],minlength=n+1)[1:]
        if np.any(strong<.35*total) or (error<4).mean()>.12:
            reject('mask includes background')
        for ys,xs in ndi.find_objects(ids):
            window=ink[ys,xs]
            if window.size>=64 and window.mean()>.88:
                reject('solid patch in stroke mask')
        result[region][ink]=np.clip(np.rint(fit),0,255).astype('uint8')
    return result
