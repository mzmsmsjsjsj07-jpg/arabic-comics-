"""Typeset black Arabic glyphs on a new transparent layer. Never edits source pages."""
import argparse
import copy
import json
from pathlib import Path
import sys
import numpy as np
from PIL import Image,ImageFont
from fontTools.ttLib import TTFont
import layout
import panels
from functools import lru_cache
from turbo import filekey

@lru_cache(8)
def cmap(path,digest):
    with TTFont(str(path),fontNumber=0,lazy=True) as font:
        return frozenset(font.getBestCmap() or {})


def typeset(doc,folder,proof=False,reuse=None):
    doc=copy.deepcopy(doc)
    active={r['id'] for r in doc['pages'][0]['regions'] if r.get('action','translate')=='translate'}
    if any(a.get('shape')=='trace' and k in active for k,a in doc['inventory'][0]['anchors'].items()):
        import tracefit
        path=(folder/doc['pages'][0]['original']).resolve()
        if not path.is_relative_to(folder.resolve()):
            raise ValueError('Use a local original')
        with Image.open(path) as im:
            tracefit.prepare(doc,im)
    book={}
    def coverage(path):
        if path not in book:
            book[path]=cmap(path,filekey(path))
        return book[path]
    replacements=[]
    anchors=doc['inventory'][0]['anchors']
    for region in doc['pages'][0]['regions']:
        if region.get('action','translate')!='translate' or region['id'] not in anchors:
            continue
        key=region['id']
        a=anchors[key]
        primary=a.get('font_file') or doc.get('font_file')
        fallbacks=a.get('fallback_fonts',doc.get('fallback_fonts',[]))
        if not isinstance(fallbacks,list):
            raise ValueError('fallback_fonts must be a list of trusted local font paths')
        need={ord(c) for c in region['ar'] if not c.isspace() and c not in '\u200c\u200d\u200e\u200f\u2066\u2067\u2068\u2069'}
        for name in [primary]+fallbacks:
            if not name or not (folder/name).is_file():
                continue
            if need <= coverage(folder/name):
                a['font_file']=name
                if name!=primary:
                    replacements.append(dict(id=key,selected=name))
                break
        else:
            raise ValueError('No supplied font covers all characters for '+key)
    plan=panels.prepare(doc,folder,proof=proof,frozen=reuse[0] if reuse else None)
    if reuse:
        plan['reused_regions']=sorted(reuse[0])
    plan['font_substitutions']=replacements
    if plan['issues']:
        return plan,None
    w,h=doc['canvas']
    if not (type(w) is int and type(h) is int and min(w,h)>0 and w*h<=65000000):
        raise ValueError('Specify canvas [width,height] for one native page')
    alpha=reuse[1] if reuse else np.zeros((h,w),dtype=np.uint8)
    row=doc['inventory'][0]
    log=[]
    for block in plan['planned']:
        key=block['id']
        if reuse and key in reuse[0]:
            log.append({k:reuse[2][key][k] for k in ('id','panel','kind','target_id','font_px','drawn','lines','safe')})
            continue
        anchor=row['anchors'][key]
        x,y,r,b=layout.rect(anchor['box'])
        if r>w or b>h:
            raise ValueError('Anchor off page: '+key)
        free=layout.interior(anchor,doc['pages'][0].get('reserved',[]))
        path=folder/block['font_file']
        size=block['font_px']
        font=ImageFont.truetype(str(path),size,layout_engine=ImageFont.Layout.RAQM)
        actual=[]
        for line,origin,box in zip(block['lines'],block['origins'],block['boxes']):
            mask,offset=font.getmask2(line,mode='L',direction='rtl',language='ar',
                                      anchor='ls',stroke_width=block['stroke_width'],stroke_filled=True)
            raster=np.asarray(mask,dtype=np.uint8).reshape(mask.size[1],mask.size[0])
            j,i=np.nonzero(raster)
            if not len(i):
                raise ValueError('No glyph ink for '+key)
            xx=origin[0]+offset[0]+i
            yy=origin[1]+offset[1]+j
            bounds=[int(xx.min()),int(yy.min()),int(xx.max()+1),int(yy.max()+1)]
            if not (box[0]<=bounds[0] and box[1]<=bounds[1] and bounds[2]<=box[2] and bounds[3]<=box[3]):
                raise ValueError('Ink exceeds measured line '+key)
            if not np.all(free[yy-y,xx-x]) or np.any(alpha[yy,xx]):
                raise ValueError('Ink collision or overflow '+key)
            alpha[yy,xx]=raster[j,i]
            actual.append(bounds)
        log.append(dict(id=key,panel=block['panel'],kind=block['kind'],target_id=key,
                        font_px=size,drawn=' '.join(block['lines']),lines=actual,safe=anchor['box']))
    if not log:
        raise ValueError('No translated blocks to typeset')
    plan['render_log']=log
    plan['ink_pixels']=int(np.count_nonzero(alpha))
    return plan,alpha


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('request',type=Path)
    parser.add_argument('output',type=Path,help='New folder for transparent lettering and the draw log')
    parser.add_argument('--proof',action='store_true')
    parser.add_argument('--source',type=Path,help='Run the read-only source audit before typesetting')
    args=parser.parse_args()
    try:
        doc=json.loads(args.request.read_text(encoding='utf-8-sig'))
        audited=None
        if args.source:
            import source_check
            audited=source_check.audit(args.source,doc)
            if audited['size']!=doc.get('canvas'):
                raise ValueError('Canvas must match the inspected source dimensions')
            if audited['issues'] and not args.proof:
                print(json.dumps(dict(ready=False,source_check=audited),ensure_ascii=False,indent=2))
                return 1
        report,alpha=typeset(doc,args.request.resolve().parent,args.proof)
        if audited is not None:
            report['source_check']=audited
        if alpha is not None:
            args.output.mkdir(exist_ok=False)
            name='proof' if args.proof else 'lettering'
            # Only font coverage, no source or cleaned image enters the renderer.
            h,w=alpha.shape
            image=Image.new('RGBA',(w,h),(0,0,0,0))
            image.putalpha(Image.fromarray(alpha))
            image.save(args.output/(name+'.png'))
            (args.output/'draw.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
        print(json.dumps(report,ensure_ascii=False,indent=2))
        return int(not report['ready'])
    except (ImportError,ValueError,TypeError,KeyError,IndexError,AttributeError,OSError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8')
    sys.exit(main())
