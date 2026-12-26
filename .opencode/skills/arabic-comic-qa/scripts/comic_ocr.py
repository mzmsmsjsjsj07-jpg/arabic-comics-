"""Local upper-case comic reader, plus selective deskew and Tesseract line rescue."""
import os,shutil,re,subprocess,io,csv
from functools import lru_cache
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from PIL import Image,ImageFont,ImageDraw

ALPHABET='ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
CONNECT=np.ones((3,3),bool)

def feature(ink):
    y,x=np.nonzero(ink)
    patch=ink[y.min():y.max()+1,x.min():x.max()+1]
    h,w=patch.shape
    thumb=Image.fromarray(patch.astype('uint8')*255).resize((16,22),Image.Resampling.BILINEAR)
    return np.r_[np.asarray(thumb,dtype='float32').ravel()/255,np.full(24,min(w/h,1.7),np.float32)]

@lru_cache(1)
def templates():
    import book
    rows=[]
    for face in dict.fromkeys([book.default_font(),'DejaVuSans-BoldOblique.ttf','DejaVuSans-Bold.ttf','DejaVuSans.ttf','LiberationSans-Bold.ttf','arial.ttf']):
        if not face:
            continue
        try:
            f=ImageFont.truetype(face,40)
        except OSError:
            continue
        for c in ALPHABET:
            im=Image.new('L',(90,90))
            ImageDraw.Draw(im).text((8,4),c,font=f,fill=255)
            rows.append(feature(np.asarray(im)>120))
    return np.array(rows,dtype='float32')

def glyph_read(ink):
    """Separate recognizer. No language pack or external process. Reject joined/ambiguous lettering."""
    rows=templates()
    if not len(rows) or not ink.any():
        return '',0
    pieces=ndi.find_objects(ndi.label(ink,CONNECT)[0])
    boxes=sorted((x.start,y.start,x.stop,y.stop) for y,x in pieces if y.stop-y.start>=ink.shape[0]*.56)
    if not 2<=len(boxes)<=48:
        return '',0
    chars=[];scores=[]
    for l,t,r,b in boxes:
        diff=rows-feature(ink[t:b,l:r])
        score=np.mean(diff*diff,axis=1).reshape(-1,len(ALPHABET)).min(axis=0)
        best,second=np.argsort(score)[:2]
        if chars and l-end>ink.shape[0]*.38:
            chars.append(' ')
        chars.append(ALPHABET[best])
        end=r
        scores.append(max(0,99-280*float(score[best])-max(0,.022-float(score[second]-score[best]))*700))
    return ''.join(chars),round(.65*np.mean(scores)+.35*min(scores),1)

def planes(gray,gpu=False):
    if gpu:
        try:
            import cupy as cp
            if cp.cuda.runtime.getDeviceCount():
                src=cp.asarray(gray)
                return (cp.asnumpy(src<115),cp.asnumpy(src>199)),'cuda'
        except Exception:
            pass
    return (gray<115,gray>199),'cpu'

def lines(ink):
    """Connect similarly sized components on a common sloped baseline, independent of balloon outline."""
    labels,n=ndi.label(ink,CONNECT)
    if not 2<=n<=100000:
        return []
    h,w=ink.shape
    rects=[]
    for y,x in ndi.find_objects(labels):
        dy,dx=y.stop-y.start,x.stop-x.start
        if 5<=dy<=max(90,min(220,h//7)) and .08*dy<=dx<=2.3*dy:
            rects.append((x.start,y.start,x.stop,y.stop))
    if not 2<=len(rects)<=16000:
        return []
    boxes=np.array(rects)
    centers=(boxes[:,:2]+boxes[:,2:])*.5
    heights=boxes[:,3]-boxes[:,1]
    tree=cKDTree(centers)
    groups={}
    root=list(range(len(rects)))
    def find(i):
        while root[i]!=i:
            root[i]=root[root[i]]
            i=root[i]
        return i
    _,neighbors=tree.query(centers,k=min(8,len(rects)))
    for i,near in enumerate(neighbors):
        for j in near[1:]:
            ht=max(heights[i],heights[j])
            if min(heights[i],heights[j])<.69*ht:
                continue
            dx,dy=abs(centers[i]-centers[j])
            if .16*ht<dx<1.85*ht and dy<min(.72*ht,.53*dx+.12*ht):
                root[find(i)]=find(j)
    for i in range(len(rects)):
        groups.setdefault(find(i),[]).append(i)
    out=[]
    for ids in groups.values():
        if not 2<=len(ids)<=55:
            continue
        xy=centers[ids]
        x,y=(xy-xy.mean(axis=0)).T
        slope=float(x@y/max(x@x,1))
        ht=float(np.median(heights[ids]))
        if abs(slope)>.62 or np.std(y-x*slope)>.21*ht:
            continue
        l,t=boxes[ids,:2].min(axis=0)
        r,b=boxes[ids,2:].max(axis=0)
        if r-l<ht or (r-l)*(b-t)>900000:
            continue
        out.append((len(ids),[int(k) for k in (l,t,r,b)],round(float(np.degrees(np.arctan(slope))),1),ht))
    return out

def prepare_line(patch):
    im=Image.fromarray(np.where(patch,0,255).astype('uint8'))
    scale=max(1,min(4,round(44/im.height)))
    im=im.resize((im.width*scale,im.height*scale),Image.Resampling.BICUBIC)
    border=Image.new('L',(im.width+28,im.height+28),255)
    border.paste(im,(14,14))
    return border

def read_lines(patches):
    """Each native TIFF frame is a separate Tesseract PSM 7 page. One launch per page batch."""
    if not patches:
        return []
    frames=[prepare_line(p) for p in patches]
    buf=io.BytesIO()
    frames[0].save(buf,'TIFF',save_all=True,append_images=frames[1:])
    proc=subprocess.run(['tesseract','stdin','stdout','-l','eng','--psm','7','tsv'],
                        input=buf.getvalue(),capture_output=True,timeout=30)
    if proc.returncode:
        raise ValueError('Check Tesseract TIFF support')
    groups=[[] for p in patches]
    seen=set()
    for row in csv.DictReader(io.StringIO(proc.stdout.decode('utf8','replace')),delimiter='\t',quoting=csv.QUOTE_NONE):
        i=int(row['page_num'])-1
        if not 0<=i<len(groups):
            raise ValueError('Unexpected OCR page number')
        seen.add(i)
        if row['level']=='5' and row['text'].strip():
            groups[i].append(row)
    if len(seen)!=len(groups):
        raise ValueError('Incomplete OCR frames')
    return [(' '.join(row['text'] for row in rows),round(sum(float(row['conf']) for row in rows)/max(1,len(rows)),1))
            for rows in groups]

def overlap(a,b):
    x,y,r,d=a
    l,t,u,v=b
    return max(0,min(r,u)-max(x,l))*max(0,min(d,v)-max(y,t))/max(1,min((r-x)*(d-y),(u-l)*(v-t)))

def detect(image,gpu=False):
    gray=image.convert('L')
    # Bound component labelling on unusually large pages. Full-page Tesseract stays native.
    if gray.width*gray.height>8000000:
        factor=(8000000/(gray.width*gray.height))**.5
        gray=gray.resize((max(1,int(gray.width*factor)),max(1,int(gray.height*factor))))
    masks,device=planes(np.asarray(gray),gpu)
    out=[]
    for inv,mask in enumerate(masks):
        for count,box,angle,ht in lines(mask):
            out.append((count,box,angle,ht,inv))
    return masks,device,out

def extract(image,path,quality=False,gpu=False):
    import source_check,surfaces
    from concurrent.futures import ThreadPoolExecutor
    engine=bool(shutil.which('tesseract'))
    with ThreadPoolExecutor(1) as pool:
        sparse=pool.submit(source_check.recognize,path) if engine else None
        masks,device,groups=detect(image,gpu)
        info=surfaces.identify(image)
        warning=None
        try:
            words=sparse.result() if sparse else []
        except (ValueError,subprocess.TimeoutExpired,OSError) as exc:
            warning=str(exc)[:240]
            engine=False
            words=[]
    words=list(words)
    proposals=surfaces.propose(image,words,info)
    sx=image.width/masks[0].shape[1]
    sy=image.height/masks[0].shape[0]
    candidates=[]
    guesses=[]
    patches=[]
    for count,small,angle,ht,inv in sorted(groups,key=lambda g:(-g[0],g[1]))[:140]:
        l,t,r,b=small
        box=[round(l*sx),round(t*sy),round(r*sx),round(b*sy)]
        # A tall initial or punctuation can sit just outside the estimated baseline.
        # Extend only when an enclosing single line's ink independently supports it.
        enclosed=False
        if abs(angle)<5:
            for hit in proposals:
                a,y,u,v=hit['ink']
                if (v-y<=1.75*ht*sy and u-a<=(r-l+5*ht)*sx and
                        a<=box[0] and u>=box[2] and overlap(box,hit['ink'])>.9):
                    enclosed=True
                    box=[a,y,u,v]
                    l,t,r,b=round(a/sx),round(y/sy),round(u/sx),round(v/sy)
                    ht=max(ht,b-t)
                    break
        matched=[w for w in words if overlap(box,w['box'])>.55]
        strong=any(w['confidence']>=85 and re.search('[a-zA-Z]{2}',w['text']) for w in matched)
        if strong and not quality:
            continue
        patch=masks[inv][t:b,l:r]
        if enclosed and not inv and sx==sy==1:
            patch=np.asarray(image.crop(tuple(box)).convert("L"))<198
        if abs(angle)>2:
            patch=ndi.rotate(patch,angle,order=0,reshape=True)
        ys,xs=np.nonzero(patch)
        if not len(ys):
            continue
        # Remove distant dots outside the deskewed line.
        mid=int(np.median(ys))
        if patch.shape[0]>ht*1.5:
            patch=patch[max(0,mid-round(ht*.68)):mid+round(ht*.68)+1]
        active=np.flatnonzero(patch.any(axis=1))
        if not active.size:
            continue
        patch=patch[active[0]:active[-1]+1]
        text,conf=glyph_read(patch)
        index=None
        if engine and conf<89 and count>=3 and len(patches)<(12 if quality else 4):
            index=len(patches)
            patches.append(patch)
        guesses.append((box,angle,inv,matched,text,conf,index))
    try:
        lines=read_lines(patches)
    except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
        warning=str(exc)[:240]
        lines=[]
    for box,angle,inv,matched,text,conf,index in guesses:
        reader='comic-glyph'
        if index is not None and lines:
            alt,score=lines[index]
            if score>conf and re.search('[a-zA-Z]{2}',alt):
                text,conf,reader=alt,score,'deskew-tesseract'
        if conf<65 or not text:
            continue
        entry=dict(text=text,box=box,confidence=float(conf),reader=reader,angle=angle,light=bool(inv))
        if any(overlap(box,e['box'])>.65 for e in candidates):
            continue
        candidates.append(entry)
        if conf>=85 and not matched:
            words.append(entry)
    if any('reader' in w for w in words):
        proposals=surfaces.propose(image,words,info)
    free=[w for w in words if w['confidence']>=78 and re.search('[a-zA-Z]{2}',w['text'])
          and not any(overlap(w['box'],s['ink'])>.6 for s in proposals)]
    return dict(warning=warning,words=words,surfaces=proposals,alternates=candidates,unboxed=free,
                readers=['comic-glyph']+(['tesseract'] if engine else []),device=device,line_retries=len(patches))
