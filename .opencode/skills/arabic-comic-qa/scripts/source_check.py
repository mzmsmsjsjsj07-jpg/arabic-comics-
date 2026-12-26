"""Audit a photographed source before lettering. Never change the input."""
import argparse
import csv
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import numpy as np
from PIL import Image
import layout


def recognize(path):
    # Tesseract works on the original file. Filter by target regions afterward.
    result=subprocess.run(['tesseract',str(path.resolve()),'stdout','-l','eng','--psm','11','tsv'],
                          capture_output=True,timeout=120)
    if result.returncode:
        raise ValueError(result.stderr.decode('utf8','replace')[:320])
    words=[]
    for row in csv.DictReader(io.StringIO(result.stdout.decode('utf8','replace')),delimiter='\t',quoting=csv.QUOTE_NONE):
        if row['level']!='5' or not row['text'].strip():
            continue
        x,y,w,h=[int(row[k]) for k in ('left','top','width','height')]
        words.append({'text':row['text'],'box':[x,y,x+w,y+h],'confidence':round(float(row['conf']),1)})
    return words


def blue_frames(image):
    """Look for thin, nearly rectangular blue selection guides, including skew."""
    from scipy import ndimage as ndi
    ratio=max(1.,max(image.size)/2000)
    pixels=np.asarray(image.convert('RGB'),dtype=np.int16)
    r,g,b=pixels.transpose(2,0,1)
    sel=(b>110)&(b-g>75)&(b-r>78)
    step=max(1,int(ratio))
    sel=sel[::step,::step]
    labels,_=ndi.label(ndi.binary_closing(sel,structure=np.ones((5,5),bool)),structure=np.ones((3,3)))
    candidates=[]
    for ys,xs in ndi.find_objects(labels):
        h,w=ys.stop-ys.start,xs.stop-xs.start
        if min(h,w)<32 or max(h,w)<70 or w*h>1_500_000:
            continue
        patch=sel[ys,xs]
        if not .003<patch.mean()<.33:
            continue
        # Project across a small slope range. Require evidence of four edges.
        def spans(a):
            yy,xx=np.nonzero(a)
            height,width=a.shape
            margin=max(3,int(.24*height))
            top=bottom=0.
            for k in np.linspace(-.09,.09,31):
                v=yy-np.rint((xx-width/2)*k).astype(int)
                good=(v>=0)&(v<height)
                counts=np.bincount(v[good],minlength=height)
                top=max(top,float(counts[:margin].max())/width)
                bottom=max(bottom,float(counts[-margin:].max())/width)
            return top,bottom
        scores=spans(patch)+spans(patch.T)
        if min(scores)>.48:
            candidates.append([int(n*step) for n in (xs.start,ys.start,xs.stop,ys.stop)])
    return candidates


def audit(path,doc,ocr=True):
    row=doc['inventory'][0]
    if len(doc['inventory'])!=1:
        raise ValueError('One image and one inventory page are required')
    view=row.get('viewport')
    with Image.open(path) as im:
        w,h=im.size
        frames=blue_frames(im)
    if not view:
        view=dict(box=[0,0,w,h],shape='inscribed')
    vx,vy,vr,vb=layout.rect(view['box'])
    if vr>w or vb>h:
        raise ValueError('Viewport exceeds source size')
    inside=layout.interior(view)
    issues=[]
    if row.get('source_type') in ('photo','screenshot'):
        issues.append(dict(code='reference_only_verify_original'))
    if frames:
        issues.extend(dict(code='possible_blue_guide',box=b) for b in frames)
    try:
        words=recognize(path) if ocr else []
    except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
        issues.append(dict(code='ocr_unavailable',detail=str(exc)))
        words=[]
    if not ocr:
        issues.append(dict(code='ocr_skipped'))
    hits={}
    sources={r['id']:r.get('src','') for r in doc.get('pages',[{'regions':[]}])[0]['regions']}
    for key in row['regions']:
        a=row['anchors'][key]
        area=layout.rect(a.get('source_box',a['box']))
        x,y,r,b=area
        if r>w or b>h:
            raise ValueError('Source region exceeds image: '+key)
        pad=max(2,round(min(b-y,r-x)*.025))
        edge=[x-pad,y-pad,r+pad,b+pad]
        if min(edge)<0 or not layout.contains(inside,view,edge):
            issues.append(dict(code='possible_cutoff',region=key))
        matched=[]
        for word in words:
            l,t,u,v=word['box']
            cx,cy=(l+u)//2,(t+v)//2
            if x<=cx<r and y<=cy<b and vx<=cx<vr and vy<=cy<vb and inside[cy-vy,cx-vx]:
                matched.append(word)
        hits[key]=matched
        if not matched:
            issues.append(dict(code='no_source_words',region=key))
        elif any(v['confidence']<75 for v in matched):
            issues.append(dict(code='verify_ocr',region=key))
        if sources.get(key):
            def norm(s):
                return re.sub('[^a-z0-9]','',s.lower())
            observed=' '.join(m['text'] for m in matched)
            if re.search(r'(--|—)\s*$',sources[key]) and not re.search(r'(--|—)\s*$',observed):
                issues.append(dict(code='verify_interruption',region=key))
            if norm(observed)!=norm(sources[key]):
                issues.append(dict(code='transcript_differs',region=key))
    return dict(size=[w,h],page=row['id'],ocr_by_region=hits,issues=issues)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('image',type=Path)
    p.add_argument('manifest',type=Path)
    p.add_argument('--no-ocr',action='store_true')
    args=p.parse_args()
    try:
        out=audit(args.image,json.loads(args.manifest.read_text(encoding='utf-8-sig')),not args.no_ocr)
    except (OSError,ImportError,KeyError,IndexError,TypeError,ValueError) as exc:
        p.error(str(exc))
    print(json.dumps(out,ensure_ascii=False,indent=2))
    return int(bool(out['issues']))


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8')
    sys.exit(main())
