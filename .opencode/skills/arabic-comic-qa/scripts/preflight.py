"""Dry-run source geometry and ink extraction on every mapped region, before translation."""
import copy
import numpy as np
from PIL import Image
import artguard,compose,inventory_check,layout,panels,surfaces,tracefit

def inspect(root,job):
    row=copy.deepcopy(job['inventory'][0])
    page=job['pages'][0]
    issues=panels.source_warnings(row)
    if job.get('check_ocr_coverage',True):
        issues+=inventory_check.missed(root,row,page)
    if not page['regions'] and not row.get('pass_reason','').strip():
        issues.append(dict(code='confirm_intentionally_unchanged_page'))
    with Image.open(compose.path_in(root,page['original'])) as raw:
        if list(raw.size)!=page['canvas']:
            raise ValueError('Source dimensions changed')
        im=raw.convert('RGB')
    pixels=np.asarray(im)
    viable=np.zeros(pixels.shape[:2],bool)
    erased=np.zeros_like(viable)
    kept=np.zeros_like(viable)
    protected=np.zeros_like(viable)
    for box in page.get('reserved',[]):
        protected[compose.crop_box(box)]=True
    retained_art=compose.reviewed_art(root,page,im.size,protected)
    kept |= retained_art
    seg=None
    assigned={}
    art=[]
    for r in page['regions']:
        key=r['id']
        try:
            a=row['anchors'][key]
            panel=row['panels'][a['panel']]
            if not layout.contains(layout.interior(panel),panel,a['box']):
                raise ValueError('hint crosses panel')
            if r.get('action')=='keep':
                if a.get('required',True) or not r.get('reason','').strip():
                    raise ValueError('required item or missing keep reason')
                kept[compose.crop_box(a.get('zone',a['box']))]=True
                continue
            if r.get('action')=='review' or not r.get('src','').strip():
                raise ValueError('resolve source and reading order first')
            if tracefit.traced(a) or 'seed' in a:
                if seg is None:
                    seg=surfaces.identify(im)
            if tracefit.traced(a):
                tracefit.trace(seg,a,panel,key)
            target=compose.crop_box(a['box'])
            free=layout.interior(a,page.get('reserved',[]))
            if not free.any() or (viable[target]&free).any():
                raise ValueError('empty or shared writable area')
            viable[target]|=free
            if artguard.is_art(a,r):
                if not artguard.box_ok(a.get('zone'),im.size) or not layout.contains(layout.interior(panel),panel,a['zone']):
                    raise ValueError('verify art zone')
                if not page.get('art_ink') or not page.get('protected') or not (page.get('art_clean') or page.get('art_repair')=='smooth'):
                    raise ValueError('need art_ink, protected and a verified cleanup method')
                art.append((key,a['zone']))
                continue
            if a.get('flat') is not True or a.get('kind') not in ('bubble','balloon','thought','caption'):
                raise ValueError('classify surface before cleanup')
            box=a.get('source_box',a['box'])
            if not layout.contains(layout.interior(panel),panel,box) or not layout.overlap(box,a['box']):
                raise ValueError('source crosses panel or misses destination')
            area=compose.crop_box(box)
            shape=a.get('source_shape',a['shape'] if box==a['box'] else 'inscribed')
            allowed=layout.interior(dict(box=box,shape=shape,exclude=a.get('exclude',[])))
            if 'seed' in a:
                bounds,own=surfaces.restrict(seg,a)
                mask=np.zeros_like(viable)
                mask[compose.crop_box(bounds)]=own
                allowed &= mask[area]
                sid=tracefit.group(seg,a)
                assigned.setdefault(sid,[]).append(key)
            if (((protected[area] & ~retained_art[area])|erased[area])&allowed).any():
                raise ValueError('protected detail or shared source')
            ink,_=compose.glyphs(pixels[area],allowed,key,a.get('traced',False))
            erased[area]|=ink
        except (ValueError,KeyError,TypeError,IndexError) as exc:
            issues.append(dict(code='check_source_geometry',region=key,detail=str(exc)))
    if (erased & kept).any():
        issues.append(dict(code='source_hits_retained_item'))
    if assigned:
        tracefit.partition(seg,row['anchors'],[k for keys in assigned.values() for k in keys])
    for sid,keys in assigned.items():
        if len(keys)>1 and not all('lobe' in row['anchors'][k] for k in keys):
            issues.append(dict(code='split_connected_replies',regions=keys))
        try:
            tracefit.check_coverage(seg,{sid:keys},erased,kept)
        except ValueError as exc:
            issues.append(dict(code='unassigned_source_ink',regions=keys,detail=str(exc)))
    if art:
        try:
            source=compose.bitmap(root,page['art_ink'],im.size)
            if page.get('art_clean'):
                with Image.open(compose.path_in(root,page['art_clean'])) as base:
                    if base.size!=im.size or (np.any(np.asarray(base.convert('RGB'))!=pixels,axis=2)&~source).any():
                        raise ValueError('art baseline differs outside original strokes')
            else:
                import art_repair
                art_repair.smooth(pixels,source,protected,art)
        except (ValueError,OSError) as exc:
            issues.append(dict(code='check_art_evidence',detail=str(exc)))
    return dict(page=page['id'],source_regions=len(page['regions']),issues=issues,
                inspect=tracefit.inspection_points(row),
                scope='Source geometry only. No Arabic, page approval, or pixel edits.')
