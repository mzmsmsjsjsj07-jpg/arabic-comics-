"""Build new, lossless, review-only proofs from verified lettering surfaces."""
from pathlib import Path
import copy, os, re, tempfile, shutil
from PIL import Image
import numpy as np
from scipy import ndimage as ndi
import printcheck
import letter,artguard,qa,layout,tracefit,inventory_check
from turbo import token,read,put,filekey

def path_in(root,name):
    p=(root/name).resolve()
    if not p.is_relative_to(root):
        raise ValueError('Use project-relative evidence')
    return p

def signature(root,doc,prefix):
    doc=copy.deepcopy(doc)
    row,p=doc['inventory'][0],doc['pages'][0]
    row.pop('approved',None)
    fonts=set()
    for obj in [doc,*row['anchors'].values()]:
        for name in [obj.get('font_file'),*obj.get('fallback_fonts',[])]:
            if name:
                fonts.add(name)
    fh={name:filekey(root/name) if (root/name).is_file() else None for name in fonts}
    evidence={key:filekey(path_in(root,p[key])) for key in ['original','art_clean','art_ink','protected'] if p.get(key)}
    if doc.get('check_ocr_coverage',True):
        ocr=root/'ocr'/(p['id']+'.json')
        evidence['ocr']=filekey(ocr) if ocr.exists() else None
    if evidence['original']!=p['source_hash']:
        raise ValueError('Original has changed')
    return token([doc,prefix,fh,evidence])

def receipt(root,doc,prefix):
    p=doc['pages'][0]
    try:
        proof=read(root/'proofs'/p['id']/'receipt.json')
        if proof['stamp']!=signature(root,doc,prefix) or not proof['files'] or proof['output'] not in proof['files']:
            return None
        if any(filekey(path_in(root,name))!=digest for name,digest in proof['files'].items()):
            return None
        if proof['approval']!=token([proof['stamp'],proof['files'],proof['output']])[:20]:
            return None
        return proof
    except (OSError,KeyError,TypeError,ValueError):
        return None

def crop_box(a):
    x,y,r,b=layout.rect(a)
    return np.s_[y:b,x:r]

def unusual(delta,bg):
    odd=np.max(np.abs(delta),axis=2)>50
    # Yellow printing: ignore only lighter blue-channel halos with stable red/green.
    # These pixels remain unchanged, outside the removal mask.
    if bg[0]>215 and bg[1]>210 and bg[2]<190:
        odd &= ~((np.max(np.abs(delta[:,:,:2]),axis=2)<17)&(delta[:,:,2]<0)&(delta[:,:,2]>-90))
    return odd

def paper_specks(rgb,mask,bg):
    """Identify isolated light scan artifacts. Never erase these to force a pass."""
    if not mask.any():
        return mask
    # No dark or saturated marks. Permit small, sparse, flat pale flecks,
    # neutral codec blocks or desaturated paper in a yellow field.
    diff=rgb.astype('int16')-np.rint(bg).astype('int16')
    pale=(rgb.min(axis=2)>=175) & ((np.ptp(rgb,axis=2)<18) | (rgb.min(2)>=193))
    if bg[0]>217 and bg[1]>210 and bg[2]<180:
        pale|=(np.abs(diff[:,:,:2]).max(axis=2)<19)&(diff[:,:,2]>0)&(diff[:,:,2]<185)
        pale|=(np.abs(diff[:,:,2])<18)&(np.abs(diff[:,:,:2]).max(axis=2)<58)&(rgb[:,:,:2].min(2)>181)
    candidates=mask & pale
    if candidates.sum()>max(6,.0018*mask.size):
        return np.zeros_like(mask)
    labels,n=ndi.label(candidates,structure=np.ones((3,3)))
    small=np.bincount(labels.ravel())<=9
    small[0]=False
    return small[labels]

def glyphs(rgb,allowed,key,traced=False):
    """Only dark marks on light flat interiors. Never fill the box or inpaint a face."""
    def reject(reason):
        raise ValueError(key+' '+reason)
    if allowed.sum()<80:
        reject('source too small')
    bg=np.median(rgb[allowed],axis=0)
    yellow=bool(traced and bg[0]>217 and bg[1]>210 and bg[2]<180)
    if bg.mean()<175 and not yellow:
        reject('dark background needs masks')
    delta=bg-rgb
    contrast=delta.mean(axis=2)
    if traced and not yellow:
        # Neutral scans: colour bleed from outside a balloon is not lettering.
        contrast=delta @ np.array([.299,.587,.114])
    if yellow:
        # Yellow ink scans often have bright blue fringing from chroma subsampling.
        # Measure on red and green; require flatness away from the letter strokes.
        contrast=delta[:,:,:2].mean(axis=2)
        bright=allowed & (rgb[:,:,2].astype(float)>bg[2]+125) & ~ndi.binary_dilation(allowed&(contrast>72),iterations=3)
        if (bright & ~paper_specks(rgb,bright,bg)).any():
            reject('yellow background has other colours')
    light=allowed & (contrast<22)
    tinted=np.ptp(bg)>55
    # Comics with yellow narration often have chroma bleed in the blue channel.
    sample=light
    if traced:
        away=light & ~ndi.binary_dilation(allowed & (contrast>72),iterations=3)
        if away.sum()>.14*allowed.sum():
            sample=away
    if light.sum()<.49*allowed.sum() or np.percentile(np.abs(delta[sample]),95)>(27 if tinted else 16) or np.percentile(np.abs(contrast[sample]),95)>17:
        reject('textured surface needs masks')
    core=allowed & (contrast>72)
    if core.sum()<4 or core.sum()>.4*allowed.sum():
        reject('source ink uncertain')
    if (core & ~ndi.binary_erosion(allowed)).any():
        reject('ink touches limit, check split or border')
    if np.any(core & (np.ptp(rgb.astype("int16"),axis=2)>max(60,float(np.ptp(bg))+25))):
        reject("coloured foreground needs masks")
    if yellow and np.any(core & (np.abs(rgb[:,:,0].astype('int16')-rgb[:,:,1])>60)):
        reject('non-neutral foreground on yellow')
    labels,n=ndi.label(core,structure=np.ones((3,3)))
    for y,x in ndi.find_objects(labels):
        if x.stop-x.start>max(35,allowed.shape[1]*.85) and y.stop-y.start<5:
            reject('possible panel rule')
    edges=ndi.binary_dilation(core,iterations=2)&(contrast>9)
    strange=unusual(delta,bg)
    if yellow:
        halo=(np.max(np.abs(delta[:,:,:2]),axis=2)<50)&(delta[:,:,2]<0)&(delta[:,:,2]>-175)
        strange &= ~(halo & ndi.binary_dilation(core,iterations=4))
    if traced:
        # A light mixed-colour rim stays untouched. Any dark hole still has to
        # be removed completely or check_coverage rejects the result.
        rim=allowed & ~ndi.binary_erosion(allowed,iterations=3)
        strange &= ~(rim & (contrast<55))
    specks=np.zeros_like(core)
    if traced:
        specks=paper_specks(rgb,allowed & ~edges & strange,bg)
    if (allowed & ~edges & strange & ~specks).sum()>2:
        reject('coloured marks need inspection')
    if traced:
        # Estimate paper using pixels away from strokes. Including the old
        # black text in that median leaves a grey echo on otherwise white paper.
        near=ndi.binary_dilation(core,structure=np.ones((3,3),bool),iterations=3)
        interior=ndi.binary_erosion(allowed)
        paper=interior & ~near & light
        if paper.sum()>=max(30,.045*allowed.sum()):
            measured=np.median(rgb[paper],axis=0)
            if np.max(np.abs(measured-bg))<=12:
                bg=measured
        # WebP chroma subsampling leaves light, desaturated letter outlines.
        # Limit halo removal to the measured fringe of dark strokes on flat paper.
        diff=rgb.astype('int16')-np.rint(bg).astype('int16')
        maxdelta=np.max(np.abs(diff),axis=2)
        fringe=interior & near & (maxdelta>=6)
        if min(bg)>228 and np.ptp(bg)<14:
            neutral=np.ptp(rgb,axis=2)<18
            edges|=fringe & neutral & (maxdelta<=70)
        elif bg[0]>190 and bg[1]>197 and bg[2]<212 and bg[2]+20<min(bg[:2]):
            same_base=np.max(np.abs(diff[:,:,:2]),axis=2)<=23
            chroma=(diff[:,:,2]>=-19)&(diff[:,:,2]<=165)
            edges|=fringe & same_base & chroma
    # Lossless, perfectly white paper can retain 1-9 levels of neutral
    # antialiasing. Include only the immediate rim of accepted dark strokes.
    if np.all(bg==255):
        rim=ndi.binary_dilation(core,structure=np.ones((3,3),bool),iterations=2)
        outside=rgb[allowed & ~rim]
        if len(outside)>=80 and np.all(outside==255):
            edges |= rim & (contrast>0) & (contrast<=9) & (np.ptp(rgb,axis=2)==0)
    return allowed & edges & ~specks,np.rint(bg).astype('uint8')

def bitmap(root,name,size):
    with Image.open(path_in(root,name)) as im:
        if im.size!=size:
            raise ValueError('Mask size mismatch')
        data=np.asarray(im.convert('L'))
    if np.any((data!=0)&(data!=255)):
        raise ValueError('Binary mask required')
    return data>0

def reviewed_art(root,page,size,protected):
    """A feature mask never grants permission to paint. Reserve boxes stay independent."""
    reason=page.get('protection_reason','')
    if reason and (not isinstance(reason,str) or not reason.strip() or not page.get('protected')):
        raise ValueError('Identify protected artwork and provide its binary mask')
    retained=np.zeros_like(protected)
    if page.get('protected'):
        mask=bitmap(root,page['protected'],size)
        if reason:
            if not mask.any() or mask.all():
                raise ValueError('Review individual protected details')
            retained=mask & ~protected
        protected |= mask
    return retained

def compose(root,doc,im,alpha,segmented=None):
    row,p=doc['inventory'][0],doc['pages'][0]
    rgb=np.array(im)
    h,w=rgb.shape[:2]
    erased=np.zeros((h,w),bool)
    safe=np.zeros_like(erased)
    zones=np.zeros_like(erased)
    protected=np.zeros_like(erased)
    art=[]
    groups={}
    claimed={}
    owners=np.zeros_like(safe)
    for box in p.get('reserved',[]):
        protected[crop_box(box)]=True
    retained_art=reviewed_art(root,p,im.size,protected)
    for r in p['regions']:
        a=row['anchors'][r['id']]
        if r.get('action')=='keep':
            protected[crop_box(a.get('zone',a['box']))]=True
    kept=retained_art.copy()
    for r in p['regions']:
        if r.get('action')=='keep':
            a=row['anchors'][r['id']]
            kept[crop_box(a.get('zone',a['box']))]=True
    original=np.asarray(im)
    for r in p['regions']:
        key=r['id']
        a=row['anchors'][key]
        if r.get('action')=='keep':
            continue
        spec=row['panels'][a['panel']]
        panel=layout.interior(spec)
        if not layout.contains(panel,spec,a['box']):
            raise ValueError('Target box crosses panel '+key)
        target=crop_box(a['box'])
        writable=layout.interior(a,p.get('reserved',[]))
        if (safe[target]&writable).any():
            raise ValueError('Overlapping writable areas '+key)
        safe[target]|=writable
        if artguard.is_art(a,r):
            art.append(key)
            if not artguard.box_ok(a.get('zone'),im.size) or not layout.contains(panel,spec,a['zone']):
                raise ValueError('Verify art zone '+key)
            area=crop_box(a['zone'])
            if zones[area].any():
                raise ValueError('Art zones overlap')
            zones[area]=True
            continue
        if a.get('kind') not in ('bubble','balloon','thought','caption') or a.get('flat') is not True:
            raise ValueError('Confirm flat source interior or supply art evidence for '+key)
        box=a.get('source_box',a['box'])
        if not qa.inside(box,(0,0,w,h)) or not layout.contains(panel,spec,box):
            raise ValueError('Source crosses panel '+key)
        if not layout.overlap(box,a['box']):
            raise ValueError('Disjoint source and destination '+key)
        area=crop_box(box)
        shape=a.get('source_shape',a['shape'] if box==a['box'] else 'inscribed')
        allowed=layout.interior(dict(box=box,shape=shape,exclude=a.get('exclude',[])))
        if 'seed' in a:
            import surfaces
            if segmented is None:
                segmented=surfaces.identify(im)
            bounds,own=surfaces.restrict(segmented,a)
            sid=tracefit.group(segmented,a)
            if sid in claimed and ('lobe' not in a or not claimed[sid]):
                raise ValueError('Split connected balloons with explicit lobes '+key)
            claimed[sid]='lobe' in a
            groups.setdefault(sid,[]).append(key)
            surface=np.zeros_like(safe)
            surface[crop_box(bounds)]=own
            # A padded search field can overlap a second field. Only the
            # actual source and destination of a bounded trace are claimed.
            if isinstance(sid,tuple) or p.get("protection_reason"):
                claimed_area=np.zeros_like(surface)
                claimed_area[area]=allowed
                claimed_area[target]|=writable
                surface &= claimed_area
            if (surface&owners).any():
                raise ValueError('Overlapping lobes '+key)
            owners|=surface
            allowed &= surface[area]
            if ((alpha[target]>0)&writable&~surface[target]).any():
                raise ValueError('Ink leaves detected balloon '+key)
        if (erased[area]&allowed).any() or ((protected[area] & ~retained_art[area])&allowed).any():
            raise ValueError('Protected or shared source '+key)
        ink,bg=glyphs(original[area],allowed,key,a.get('traced',False))
        shared=crop_box([max(box[0],a['box'][0]),max(box[1],a['box'][1]),
                         min(box[2],a['box'][2]),min(box[3],a['box'][3])])
        if not (alpha[shared]>0).any():
            raise ValueError('No replacement ink in source footprint '+key)
        if 'seed' in a:
            remaining=surface.copy()
            remaining[area]&=~allowed
            # Dark holes outside the chosen box may be a second line or a reply.
            extra=int((remaining & ~kept & (segmented[0]<150)).sum())
            if not isinstance(sid,tuple) and extra>=max(4,int(.001*surface.sum())):
                raise ValueError('Unassigned dark marks in assigned surface '+key)
        if (zones[area]&ink).any():
            raise ValueError('Art and bubble overlap '+key)
        erased[area]|=ink
        rgb[area][ink]=bg
        check=writable
        if a.get('traced') and r.get('lines'):
            # Test the actual line rectangles, including spaces. Untouched
            # margins and tails are not part of a line.
            check=np.zeros_like(writable)
            ox,oy=a['box'][:2]
            for l,t,u,v in r['lines']:
                check[t-oy:v-oy,l-ox:u-ox]=True
        delta=bg.astype('int16')-rgb[target]
        unexpected=unusual(delta,bg)
        if a.get('traced') and bg[0]>217 and bg[1]>210 and bg[2]<180:
            unexpected &= ~((np.abs(delta[:,:,:2]).max(axis=2)<50)&(delta[:,:,2]<0)&(delta[:,:,2]>-175))
        if a.get('traced'):
            unexpected &= ~paper_specks(rgb[target],check & unexpected,bg)
        if (check & unexpected).sum()>2:
            raise ValueError('Target includes original marks or textured background '+key)
    if groups:
        tracefit.check_coverage(segmented,groups,erased,kept)
    if art:
        if not all(p.get(k) for k in ('art_ink','protected')):
            raise ValueError('Keep original art. Missing masks for '+','.join(art))
        source=bitmap(root,p['art_ink'],im.size)
        areas=[(key,row['anchors'][key]['zone']) for key in art]
        if (source & ~zones).any() or (source & protected).any():
            raise ValueError('Art ink outside zone or on protected detail')
        if p.get('art_clean'):
            if p.get('art_repair'):
                raise ValueError('Choose either art_clean or art_repair')
            with Image.open(path_in(root,p['art_clean'])) as bg:
                if bg.size!=im.size:
                    raise ValueError('Incorrect art baseline size')
                clean=np.asarray(bg.convert('RGB'))
        elif p.get('art_repair')=='smooth':
            import art_repair
            clean=art_repair.smooth(original,source,protected,areas)
        else:
            raise ValueError('Keep original art. Missing art_clean for '+','.join(art))
        if (source & ~zones).any() or (erased & zones).any() or (np.any(clean!=np.asarray(im),axis=2)&~source).any():
            raise ValueError('Art cleanup outside source glyphs')
        for key,box in areas:
            a=row['anchors'][key]
            if a.get('ink_color')=='source':
                region=crop_box(box)
                pixels=original[region][source[region]]
                diff=np.abs(pixels.astype('int16')-clean[region][source[region]]).max(axis=1)
                core=pixels[diff>=48]
                if len(core)<8:
                    raise ValueError('Too little original title ink '+key)
                # Dominant opaque colour rather than averaging a dark outline and a bright fill.
                labels,counts=np.unique(core//24,axis=0,return_counts=True)
                group=core[np.all(core//24==labels[counts.argmax()],axis=1)]
                a['ink_color']='#%02x%02x%02x'%tuple(np.median(group,axis=0).astype(int))
        rgb[source]=clean[source]
        erased|=source
    target=alpha>0
    if (target&~safe).any() or ((target|erased)&protected).any():
        raise ValueError('Unassigned ink or protected pixels')
    clean=Image.fromarray(rgb)
    result,p['print_colors']=printcheck.combine(clean,alpha,p,row['anchors'])
    masks={'mask':erased|target,'source_ink':erased,'target_ink':target,'protected':protected}
    return clean,result,masks

def candidate(root,job,prefix,refresh=False):
    doc=copy.deepcopy(job)
    row,p=doc['inventory'][0],doc['pages'][0]
    pid=p['id']
    if row.get('verified') is not True or not re.fullmatch('p[0-9]+',pid):
        raise ValueError('Verify inventory before rendering')
    base=root/'proofs'/pid
    rec=base/'receipt.json'
    if not refresh and receipt(root,job,prefix):
        return 'cached',str(rec)
    stamp=signature(root,job,prefix)
    base.mkdir(parents=True,exist_ok=True)
    def save_image(key,im,name):
        path=base/name
        with tempfile.NamedTemporaryFile(dir=base,delete=False) as tmp:
            if name.endswith('.webp'):
                im.save(tmp,'WEBP',lossless=True,method=3)
            else:
                im.save(tmp,'PNG',compress_level=3)
        os.replace(tmp.name,path)
        p[key]=path.relative_to(root).as_posix()
    def hold(errors):
        put(base/'review.json',dict(page=pid,stamp=stamp,issues=errors))
        return 'review',str(base/'review.json')
    reuse=None
    if not refresh:
        import repair
        try:
            patched=repair.output(root,job,prefix,base,stamp)
            if patched:
                return patched
        except (OSError,ValueError,TypeError,KeyError) as exc:
            return hold([dict(code='repair_blocked',detail=str(exc))])
        old=base/'review.json'
        if old.exists():
            try:
                review=read(old)
                if review.get('stamp')==stamp and review.get('issues'):
                    return 'review',str(old)
            except (ValueError,OSError,AttributeError):
                pass
        if rec.exists():
            reuse=repair.prior(root,job,prefix,base)
    else:
        (base/'repair.json').unlink(missing_ok=True)
    if row.get('source_type') in ('photo','screenshot'):
        return hold([{'code':'reference_only_verify_original'}])
    if any(r.get('action')=='review' for r in p['regions']):
        return hold([{'code':'unresolved_source'}])
    rec.unlink(missing_ok=True)
    translating=[r for r in p['regions'] if r.get('action','translate')=='translate']
    if doc.get('scene_memory'):
        import story
        failed=[dict(code=c,region=r['id']) for r in translating if r.get('ar')
                for c in story.violations(doc['scene_memory'],row,r)]
        if failed:
            return hold(failed)
    if doc.get('check_ocr_coverage',True):
        uncovered=inventory_check.missed(root,row,p)
        if uncovered:
            return hold(uncovered)
    if not translating:
        if not row.get('pass_reason','').strip():
            return hold([{'code':'confirm_intentionally_unchanged_page'}])
        check=dict(doc,mode='text',require_panels=bool(p['regions']))
        if not p['regions']:
            check['inventory'][0].pop('panels',None)
        audit=qa.check(check,root)
        p['output']=p['original']
    else:
        if any(not r.get('ar','').strip() for r in translating):
            return hold([{'code':'translation_pending'}])
        with Image.open(path_in(root,p['original'])) as src:
            if src.size!=tuple(doc['canvas']) or ('A' in src.getbands() or 'transparency' in src.info) and src.convert('RGBA').getchannel('A').getextrema()!=(255,255):
                raise ValueError('Verify dimensions or transparency')
            im=src.convert('RGB')
        try:
            segmented=tracefit.prepare(doc,im)
        except ValueError as exc:
            return hold([{'code':'unsafe_surface','detail':str(exc)}])
        plan,alpha=letter.typeset(doc,root,reuse=reuse)
        if alpha is None or not plan['ready']:
            return hold(plan['issues'])
        log={r['id']:r for r in plan['render_log']}
        if set(log)!={r['id'] for r in translating}:
            raise ValueError('Lost draw call')
        for r in translating:
            r.update(log[r['id']])
        try:
            clean,result,masks=compose(root,doc,im,alpha,segmented)
        except ValueError as exc:
            return hold([{'code':'unsafe_cleanup','detail':str(exc)}])
        p['proof_version']='3.7'
        save_image('letter_alpha',Image.fromarray(alpha),'letter_alpha.png')
        save_image('cleaned',clean,'clean.png')
        for key,mask in masks.items():
            save_image(key,Image.fromarray(mask.astype('uint8')*255),key+'.png')
        ext=doc.get('format','webp')
        if ext not in ('webp','png'):
            raise ValueError('Choose lossless webp or png')
        save_image('output',result,'page.'+ext)
        with Image.open(root/p['output']) as stored:
            if stored.convert('RGB').tobytes()!=result.tobytes():
                raise ValueError('Output lost pixel fidelity')
        plan['inspect']=tracefit.inspection_points(row)
        put(base/'draw.json',plan)
        audit=qa.check(doc,root)
    put(base/'qa.json',audit)
    # This snapshot is next to the project manifest so all paths resolve identically.
    snapshot=root/(pid+'.proof.json')
    put(snapshot,doc)
    if audit['issues']:
        # Only subjective language warnings may receive a specific human disposition.
        editorial={'check_negation','check_numbers','punctuation','repeated_word',
                   'possible_merged_reply','same_translation','check_term','latin_text'}
        unresolved=[]
        for i in audit['issues']:
            if i['level']=='review' and i['code'] in editorial:
                region=next((x for x in p['regions'] if x['id']==i['region']),{})
                ref=token([pid,i,p['source_hash'],region.get('src'),region.get('ar')])[:20]
                i['reference']=ref
                note=row.get('resolutions',{}).get(ref)
                if isinstance(note,str) and len(note.strip())>=8:
                    i['reviewed_reason']=note
                    continue
            unresolved.append(i)
        put(base/'qa.json',audit)
        if unresolved:
            return hold(unresolved)
    if stamp!=signature(root,job,prefix):
        raise ValueError('Inputs changed during build')
    (base/'review.json').unlink(missing_ok=True)
    files=[root/p['output'],base/'qa.json',snapshot]
    if translating:
        files+=[base/'draw.json',root/p['cleaned'],root/p['letter_alpha']]+[root/p[k] for k in masks]
    hashes={q.relative_to(root).as_posix():filekey(q) for q in files}
    approval=token([stamp,hashes,p['output']])[:20]
    put(rec,dict(stamp=stamp,output=p['output'],files=hashes,approval=approval))
    return 'candidate',str(rec)
