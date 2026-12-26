"""Receipt-bound local recovery. Never infer source art from a damaged proof."""
import os,tempfile,copy
import numpy as np
from PIL import Image
import turbo,qa,printcheck

def prior(root,job,prefix,base):
    """Admit unchanged blocks only if undoing the text edits recreates the exact prior inputs."""
    import compose
    try:
        candidate=copy.deepcopy(job)
        p=candidate['pages'][0]
        old=turbo.read(root/(p['id']+'.proof.json'))['pages'][0]
        saved={r['id']:r for r in old['regions']}
        dirty=set()
        for r in p['regions']:
            if r.get('action','translate')=='translate' and r.get('ar')!=saved[r['id']].get('ar'):
                dirty.add(r['id'])
                r['ar']=saved[r['id']]['ar']
        if not dirty or not compose.receipt(root,candidate,prefix):
            return None
        draw=turbo.read(base/'draw.json')
        frozen={b['id']:b for b in draw['planned'] if b['id'] not in dirty}
        if not frozen:
            return None
        with Image.open(root/old['letter_alpha']) as alpha:
            layer=np.array(alpha)
        for key in dirty:
            for l,t,r,b in saved[key]['lines']:
                layer[t:b,l:r]=0
        return frozen,layer,{k:r for k,r in saved.items() if k in frozen}
    except (OSError,ValueError,KeyError,TypeError,IndexError):
        return None

def output(root,job,prefix,base,stamp):
    import compose
    rec=base/'receipt.json'
    note=base/'repair.json'
    if not rec.exists():
        return
    try:
        proof=turbo.read(rec)
        if proof['stamp']!=stamp:
            return
        files=proof['files']
        name=proof['output']
        if name not in files or proof['approval']!=turbo.token([stamp,files,name])[:20]:
            return
        dest=compose.path_in(root,name)
        if dest.parent!=base or dest.name not in ('page.png','page.webp'):
            return
        if any(turbo.filekey(compose.path_in(root,k))!=v for k,v in files.items() if k!=name):
            return
        pid=job['pages'][0]['id']
        snap=turbo.read(root/(pid+'.proof.json'))
        page=snap['pages'][0]
        row=snap['inventory'][0]
        if page['output']!=name or any(page[k] not in files for k in ('cleaned','letter_alpha')):
            return
    except (OSError,ValueError,KeyError,TypeError,IndexError):
        return
    history=turbo.read(note) if note.is_file() else {}
    tries=history.get('tries',0) if history.get('stamp')==stamp else 0
    if tries>=2:
        raise ValueError('Two repairs reached. Inspect storage and layers before --refresh')
    log=dict(tries=tries+1,stamp=stamp,verified=False)
    turbo.put(note,log)
    with Image.open(root/page['cleaned']) as clean, Image.open(root/page['letter_alpha']) as alpha:
        expected,_=printcheck.combine(clean.convert('RGB'),np.asarray(alpha),page,row['anchors'])
    try:
        with Image.open(dest) as im:
            if im.size!=expected.size:
                raise ValueError('Dimensions changed')
            actual=np.array(im.convert('RGB'))
        mask=np.any(actual!=np.asarray(expected),axis=2)
        actual[mask]=np.asarray(expected)[mask]
        fixed=Image.fromarray(actual)
        log.update(pixels=int(mask.sum()),regions=[k for k,a in row['anchors'].items()
                   if mask[compose.crop_box(a['box'])].any()],mode='pixel_patch')
    except (OSError,ValueError):
        fixed=expected
        log.update(mode='restore_layer_composite')
    with tempfile.NamedTemporaryFile(dir=base,delete=False) as temp:
        tempname=temp.name
    try:
        if dest.suffix=='.webp':
            fixed.save(tempname,'WEBP',lossless=True,method=3)
        else:
            fixed.save(tempname,'PNG',compress_level=3)
        from pathlib import Path
        if turbo.filekey(Path(tempname))!=files[name] or compose.signature(root,job,prefix)!=stamp:
            raise ValueError('Restoration differs from the accepted bytes')
        # Precommit QA on a staged proof, including current original and protected masks.
        page['output']=Path(tempname).relative_to(root).as_posix()
        audit=qa.check(snap,root)
        previous=turbo.read(base/'qa.json')['issues']
        prior=[{k:v for k,v in issue.items() if k not in ('reference','reviewed_reason')} for issue in previous]
        if audit['issues']!=prior or any(i['level']=='error' for i in audit['issues']):
            raise ValueError('Restored proof failed the second audit')
        os.replace(tempname,dest)
        if not compose.receipt(root,job,prefix):
            raise ValueError('Recheck the source layers and restored result')
        turbo.put(note,dict(log,verified=True))
        (base/'review.json').unlink(missing_ok=True)
        return 'repaired',str(note)
    finally:
        if os.path.exists(tempname):
            os.unlink(tempname)
