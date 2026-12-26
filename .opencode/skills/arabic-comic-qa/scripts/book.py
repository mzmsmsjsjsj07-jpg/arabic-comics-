"""Create a working book, extract OCR evidence, build audited candidates, and release a CBZ."""
import argparse, importlib.metadata, importlib.util, io, json, os, shutil, sys, tempfile, time, zipfile
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,wait,FIRST_COMPLETED
from turbo import read,put,token,filekey,validate,restore,exclusive,pack,page_context

ROOT=Path(__file__).resolve().parent
def doctor():
    versions={}
    required={'Pillow':'PIL','fonttools':'fontTools','numpy':'numpy','scipy':'scipy'}
    missing=[]
    for package,module in required.items():
        try:
            __import__(module)
            versions[package]=importlib.metadata.version(package)
        except (ImportError,importlib.metadata.PackageNotFoundError):
            missing.append(package)
    if 'Pillow' not in missing:
        from PIL import features
        for name in ['raqm','webp']:
            if not features.check(name):
                missing.append(name)
    if sys.version_info<(3,9):
        missing.append('Python 3.9+')
    return dict(python=sys.version.split()[0],versions=versions,missing=missing,
                comic_reader='local latin templates' if default_font() else 'check Latin fonts',
                gpu_requested=os.environ.get('COMIC_GPU')=='1',
                tesseract=shutil.which('tesseract'),font=default_font())

def default_font():
    for f in [Path(os.environ.get('WINDIR','C:/Windows'))/'Fonts'/n for n in ['arialbd.ttf','tahomabd.ttf','arial.ttf']]+[
            Path('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'),
            Path('/System/Library/Fonts/Supplemental/Arial Bold.ttf')]:
        if f.is_file():
            return str(f.resolve())
    return None

def local(root,name):
    path=(root/name).resolve()
    if not path.is_relative_to(root):
        raise ValueError('Use local project files')
    return path

def create(archive,root,order,font):
    from PIL import Image
    from paired import entries,natural
    if root.exists():
        raise ValueError('Use a new folder or resume the existing book.json')
    if font and not font.is_file():
        raise ValueError('Font not found')
    root.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp, zipfile.ZipFile(archive) as z:
        base=Path(tmp)/'project'
        (base/'source').mkdir(parents=True)
        src=entries(z)
        keys=sorted(src,key=natural) if order=='natural' else list(src)
        doc=dict(mode='pages',order=order,translation_scope='page',check_ocr_coverage=True,require_address=True,require_panels=True,
                 font_file=str(font.resolve()) if font else default_font(),cast={},glossary={},
                 inventory=[],pages=[])
        for i,k in enumerate(keys,1):
            e=src[k]
            pid='p%04d'%i
            name='source/'+pid+Path(e.filename).suffix.lower()
            dest=base/name
            with z.open(e) as file,dest.open('xb') as f:
                shutil.copyfileobj(file,f)
            with Image.open(dest) as im:
                if im.width*im.height>65000000 or getattr(im,'n_frames',1)!=1:
                    raise ValueError('Unsupported frame count or size for '+k)
                im.load()
                canvas=list(im.size)
            doc['inventory'].append(dict(id=pid,verified=False,regions=[],anchors={},panels={}))
            doc['pages'].append(dict(id=pid,chapter='1',original=name,member=e.filename,
                                     source_hash=filekey(dest),canvas=canvas,regions=[]))
        put(base/'book.json',doc)
        put(base/'source-index.json',index(doc))
        base.rename(root)
    return dict(manifest=str(root/'book.json'),pages=len(keys),first=keys[:4],order=order,
                reordered=list(src)!=keys,awaiting_inventory=len(keys))

def index(doc):
    return [{k:p[k] for k in ('id','original','member','source_hash','canvas')} for p in doc['pages']]

def selected(doc,spec):
    ids=[p['id'] for p in doc['pages']]
    if not spec:
        return ids
    picked=set()
    for expr in spec.split(','):
        a,_,b=expr.partition('-')
        l,r=int(a),int(b or a)
        if not 1<=l<=r<=len(ids):
            raise ValueError('Use one-based page ranges, e.g. 1-5,8')
        picked.update(ids[l-1:r])
    return [i for i in ids if i in picked]

def ocr(page,path,quality=False,gpu=False):
    import comic_ocr
    from PIL import Image
    with Image.open(path) as im:
        result=comic_ocr.extract(im,path,quality,gpu)
    words=result['words']
    return dict(result,page=page['id'],source_hash=page['source_hash'],
                low_confidence=sum(w['confidence']<75 for w in words),
                status='compare_with_source' if words else 'no_words_verify_page')

def work(job):
    stage,root,doc,prefix,refresh=job
    p=doc['pages'][0]
    pid=p['id']
    original=local(root,p['original'])
    if filekey(original)!=p['source_hash']:
        raise ValueError('Changed original for '+pid)
    if stage=='preflight':
        import preflight
        import compose
        stamp=compose.signature(root,doc,prefix)
        dest=root/'preflight'/(pid+'.json')
        if not refresh and dest.is_file():
            try:
                old=read(dest)
                digest=old.pop('digest')
                if old['stamp']==stamp and old['page']==pid and token(old)==digest:
                    return ('review' if old['issues'] else 'cached'),str(dest)
            except (ValueError,KeyError,TypeError,AttributeError,OSError,IndexError):
                pass
        report=preflight.inspect(root,doc)
        if stamp!=compose.signature(root,doc,prefix):
            raise ValueError('Evidence changed during preflight')
        report['stamp']=stamp
        report['digest']=token(report)
        put(dest,report)
        return ('review' if report['issues'] else 'checked'),str(dest)
    if stage in ('extract','prefetch'):
        engine=shutil.which('tesseract')
        quality=doc.get('_quality',False)
        gpu=os.environ.get('COMIC_GPU')=='1'
        stamp=token([prefix,p['source_hash'],engine,Path(engine).stat().st_mtime_ns if engine else 0,
                     doc.get('engine_revision'),quality,gpu])
        result=root/'ocr'/(pid+'.json')
        ahead=root/'.comic-turbo'/'ahead'/(pid+'.json')
        for cache in (result,ahead):
            if not refresh and cache.is_file():
                try:
                    data=read(cache)
                    if (data.get('stamp')==stamp and data['page']==pid and data['source_hash']==p['source_hash']
                            and data.pop('digest')==token(data)):
                        if stage=='extract' and cache==ahead:
                            put(result,dict(data,digest=token(data)))
                            ahead.unlink(missing_ok=True)
                        return 'cached',str(result if stage=='extract' else cache)
                except (ValueError,OSError,KeyError,TypeError,AttributeError):
                    pass
        evidence=dict(ocr(p,original,quality,gpu),stamp=stamp)
        if filekey(original)!=p['source_hash']:
            raise ValueError('Source changed during OCR')
        dest=result if stage=='extract' else ahead
        put(dest,dict(evidence,digest=token(evidence)))
        return 'extracted',str(dest)
    import compose
    return compose.candidate(root,doc,prefix,refresh)

def common_job(doc,i):
    row=doc['inventory'][i]
    p=doc['pages'][i]
    job=dict({k:v for k,v in doc.items() if k not in ('inventory','pages')},
             inventory=[row],pages=[p],canvas=p['canvas'],mode='pages',require_panels=True)
    if doc.get('translation_scope')=='page':
        job['cast'],job['glossary']=page_context(doc,row,p)
    if job.pop('story',None):
        import story
        active=story.select(doc,row,p,i)
        if active:
            job['scene_memory']=active
    return job

def execute(stage,root,doc,ids,workers,refresh,prefix):
    selected_ids=set(ids)
    jobs=[]
    summary=dict(stage=stage,pages=len(ids),cached=0,processed=0,review={},failed={})
    start=time.monotonic()
    for i,p in enumerate(doc['pages']):
        if p['id'] not in selected_ids:
            continue
        if stage in ('preflight','build') and doc['inventory'][i].get('verified') is not True:
            summary['review'][p['id']]='verify_inventory'
            continue
        jobs.append(i)
    if jobs:
        import adaptive
        mode=adaptive.current(root/'.comic-turbo'/'book.json')
        workers=adaptive.workers(doc,jobs,stage,mode,workers)
        summary.update(workers=workers,profile=mode)
        if mode=='quality' and stage in ('extract','prefetch'):
            doc=dict(doc,_quality=True)
        with ProcessPoolExecutor(max_workers=min(workers,len(jobs))) as pool:
            # Bound queued page data and avoid filling the model context with 1,000 lines.
            active={}
            iterator=iter(jobs)
            n=0
            while n<len(jobs):
                while len(active)<2*workers:
                    i=next(iterator,None)
                    if i is None:
                        break
                    job=(stage,root,common_job(doc,i),prefix,refresh)
                    active[pool.submit(work,job)]=doc['pages'][i]['id']
                for f in wait(active,return_when=FIRST_COMPLETED).done:
                    key=active.pop(f)
                    n+=1
                    try:
                        status,path=f.result()
                        if status=='review':
                            summary['review'][key]=path
                        else:
                            summary['processed']+=1
                            summary['cached']+=int(status=='cached')
                            if status=='repaired':
                                summary.setdefault('repaired',{})[key]=path
                    except Exception as exc:
                        summary['failed'][key]=str(exc)
                    if n==1 or n==len(jobs) or n%max(1,len(jobs)//40)==0:
                        print(f'{stage} {n}/{len(jobs)} {key}',file=sys.stderr,flush=True)
    summary['seconds']=round(time.monotonic()-start,3)
    put(root/(stage+'-summary.json'),summary)
    return summary

def approved_outputs(root,doc,prefix):
    import compose
    if not any(r.get('action','translate')=='translate' for p in doc['pages'] for r in p['regions']):
        raise ValueError('No translated items in this book')
    outputs=[]
    for i,p in enumerate(doc['pages']):
        job=common_job(doc,i)
        row=job['inventory'][0]
        pid=p['id']
        if row.get('verified') is not True or filekey(local(root,p['original']))!=p['source_hash']:
            raise ValueError('Verify source for '+pid)
        proof=compose.receipt(root,job,prefix)
        if not proof or row.get('approved')!=proof['approval']:
            raise ValueError('Build and visually approve current candidate '+pid)
        path=local(root,proof['output'])
        name=str(Path(p['member'].replace('\\','/')).with_suffix(path.suffix)).replace('\\','/')
        outputs.append((name,path,proof['files'][proof['output']],p['canvas']))
    return outputs

def verify_reader(archive,outputs):
    import hashlib
    from PIL import Image
    names=[x[0] for x in outputs]
    with zipfile.ZipFile(archive) as z:
        if not names or z.namelist()!=names or len(set(names))!=len(names):
            raise ValueError('Archive order or count differs')
        for name,path,digest,size in outputs:
            if z.getinfo(name).file_size!=path.stat().st_size:
                raise ValueError('Packaged size changed for '+name)
            data=z.read(name)
            if hashlib.sha256(data).hexdigest()!=digest:
                raise ValueError('Packaged bytes changed for '+name)
            with Image.open(io.BytesIO(data)) as im:
                im.load()
                if list(im.size)!=size or getattr(im,'n_frames',1)!=1:
                    raise ValueError('Packaged dimensions or frames changed for '+name)
    return dict(archive=str(archive),pages=len(names),bytes=archive.stat().st_size,verified=True)

def release(root,doc,prefix,out):
    if out.exists() or out.suffix.lower()!='.cbz':
        raise ValueError('Choose a fresh .cbz path')
    out.parent.mkdir(parents=True,exist_ok=True)
    outputs=approved_outputs(root,doc,prefix)
    with tempfile.TemporaryDirectory(dir=out.parent) as temp:
        tmp=Path(temp)/'check.cbz'
        with zipfile.ZipFile(tmp,'x',compression=zipfile.ZIP_STORED) as z:
            for name,path,digest,size in outputs:
                z.write(path,name)
        verify_reader(tmp,outputs)
        if out.exists():
            raise ValueError('Destination already exists')
        try:
            os.link(tmp,out)
        except FileExistsError:
            raise
        except OSError:
            # Filesystems without hard links (including exFAT).
            with out.open('xb') as f:
                with tmp.open('rb') as reader:
                    shutil.copyfileobj(reader,f)
            if filekey(tmp)!=filekey(out):
                raise ValueError('Copy verification failed')
    return dict(archive=str(out),pages=len(outputs),bytes=out.stat().st_size,verified=True)

def coverage(root,doc,prefix):
    """Report measured progress over the entire manifest, including unmapped pages."""
    import compose,qa
    pages=len(doc['pages'])
    mapped=checked=approved=assigned=translated=0
    unresolved={}
    retained={}
    for i,p in enumerate(doc['pages']):
        row=doc['inventory'][i]
        pid=p['id']
        if row.get('verified') is not True:
            unresolved[pid]=dict(stage='inventory')
            continue
        mapped+=1
        todo=[]
        for r in p['regions']:
            action=r.get('action','translate')
            if action=='keep':
                retained.setdefault(pid,[]).append(r['id'])
                continue
            assigned+=1
            ar=r.get('ar','').strip()
            if action!='translate' or not ar or (any(c.isalpha() for c in r.get('src','')) and not qa.arabic(ar)):
                todo.append(r['id'])
            else:
                translated+=1
        if todo:
            unresolved[pid]=dict(stage='source_or_translation',ids=todo)
        elif not p['regions'] and not row.get('pass_reason','').strip():
            unresolved[pid]=dict(stage='confirm_silent_page')
        else:
            proof=compose.receipt(root,common_job(doc,i),prefix)
            if not proof:
                unresolved[pid]=dict(stage='build_or_repair')
                continue
            checked+=1
            if proof['approval']!=row.get('approved'):
                unresolved[pid]=dict(stage='visual_check')
            else:
                approved+=1
    return dict(total_pages=pages,mapped_pages=mapped,current_proofs=checked,approved_pages=approved,
                mapped_text_items=assigned,translated_items=translated,retained=retained,
                unresolved=unresolved,approved_percent=(approved*10000//pages)/100 if pages else None,
                ready_for_complete=bool(translated and approved==pages and not retained and not unresolved))

def require_complete(report):
    if not report['ready_for_complete']:
        raise ValueError('Incomplete book. Run coverage and resolve pending pages or retained items.')


def run(args):
    if args.stage=='doctor':
        return doctor()
    if args.stage=='init':
        return create(args.archive,args.project.resolve(),args.order,args.font)
    root=args.project.resolve()
    path=root/'book.json'
    if not path.is_file():
        raise ValueError('Missing book.json')
    with exclusive(root/'.comic-turbo'/('ahead' if args.stage=='prefetch' else path.name)):
        saved=read(path)
        validate(saved,'build')
        if index(saved)!=read(root/'source-index.json'):
            raise ValueError('Book structure changed. Check source-index.json.')
        if args.stage=='story':
            import story
            changed=story.merge(saved,read(args.input))
            put(path,saved)
            return dict(updated=changed,records=len(saved.get('story',{})))
        import copy
        doc=copy.deepcopy(saved)
        pending=[] if args.stage in ('prepare','extract','prefetch','draft','map') else restore(doc,root/'.comic-turbo'/path.name)
        info=doctor()
        prefix=token([sys.version,info['versions'],[filekey(p) for p in sorted(ROOT.glob('*.py'))]])
        if args.stage in ("extract","prepare","prefetch"):
            prefix=token([sys.version,filekey(ROOT/"source_check.py"),filekey(ROOT/"surfaces.py"),filekey(ROOT/"comic_ocr.py"),default_font(),info["versions"].get("Pillow")])
        if args.stage=='prefetch':
            ids=set(selected(doc,args.pages))
            todo=[p['id'] for p,r in zip(doc['pages'],doc['inventory']) if p['id'] in ids and
                  not r.get('verified') and not r.get('regions') and not p['regions']][:args.limit]
            return execute('prefetch',root,doc,todo,args.workers,args.refresh,prefix)
        if args.stage=='prepare':
            import inventory_check
            selection=set(selected(doc,args.pages))
            items=[p for p,row in zip(doc['pages'],doc['inventory']) if p['id'] in selection
                   and not row.get('verified') and not row.get('regions') and not p['regions']]
            if not items:
                return dict(proposals=[],remaining_inventory=0)
            batch=items[:args.limit]
            info=execute('extract',root,doc,[p['id'] for p in batch],args.workers,args.refresh,prefix)
            return dict(proposals=[inventory_check.compact_proposal(root,p) for p in batch
                                   if p['id'] not in info['failed']],failed=info['failed'],
                        cached=info['cached'],remaining_inventory=len(items))
        if args.stage=='coverage':
            return coverage(root,doc,prefix)
        if args.stage=='status':
            todo={p['id'] for p in pending}
            import compose
            counts={}
            first={}
            for i,page in enumerate(doc['pages']):
                pid=page['id']
                row=doc['inventory'][i]
                chapter=page.get('chapter','1')
                if not row.get('verified'):
                    stage='inventory'
                elif pid in todo:
                    stage='translate'
                elif any(r.get('action')=='review' for r in page['regions']):
                    stage='resolve_source'
                else:
                    receipt=compose.receipt(root,common_job(doc,i),prefix)
                    if not receipt:
                        stage='build_or_repair'
                    elif receipt['approval']!=row.get('approved'):
                        stage='visual_check'
                    else:
                        stage='approved'
                group=counts.setdefault(chapter,{})
                group[stage]=group.get(stage,0)+1
                if stage!='approved' and chapter not in first:
                    first[chapter]=dict(id=pid,stage=stage)
            return dict(pages=len(doc['pages']),chapters=counts,next_by_chapter=first)
        if args.stage=='draft':
            import inventory_check
            return inventory_check.draft(root,doc,selected(doc,args.pages),args.output)
        if args.stage=='map':
            updates=read(args.input)
            if not isinstance(updates,list) or not updates:
                raise ValueError('Supply an array of source page maps')
            byid={p['id']:i for i,p in enumerate(saved['pages'])}
            seen=set()
            for m in updates:
                pid=m['id']
                if pid in seen:
                    raise ValueError('Repeated map')
                seen.add(pid)
                n=byid[pid]
                row,page=saved['inventory'][n],saved['pages'][n]
                if row.get('verified') or row.get('regions') or page.get('regions'):
                    raise ValueError('Edit existing records directly, map only imports new pages')
                if m.get('verified') is not True:
                    raise ValueError('Visually verify source and all IDs first')
                if 'ref' in m:
                    import inventory_check
                    m=inventory_check.expand(root,page,m)
                    row['proposal_review']=dict(ref=m['ref'],discard=m.get('discard',{}))
                row.update(verified=True,turns=m.get('turns',{}),panels={k:dict(box=v,shape='inscribed') if isinstance(v,list) else v
                           for k,v in m.get('panels',{}).items()})
                for field in ('source_type','viewport'):
                    if field in m:
                        row[field]=m[field]
                if 'ocr_notes' in m:
                    row['ocr_notes']=m['ocr_notes']
                if m.get('pass_reason'):
                    row['pass_reason']=m['pass_reason']
                for k in ['protected','art_ink','art_clean']:
                    if k in m:
                        if not local(root,m[k]).is_file():
                            raise ValueError('Missing local '+k+' for '+pid)
                        page[k]=m[k]
                for k in ['scene','chapter','reserved','art_repair','protection_reason']:
                    if k in m:
                        page[k]=m[k]
                for item in m['items']:
                    r={k:item[k] for k in ('id','src','ar','context','action','reason') if k in item}
                    anchor={k:v for k,v in item.items() if k not in r}
                    if anchor['panel'] not in row['panels'] or not anchor.get('kind'):
                        raise ValueError('Check panel and surface for '+r['id'])
                    if r.get('action','translate')=='translate':
                        if anchor.get('flat') is True and anchor['kind'] in ('bubble','balloon','thought','caption'):
                            anchor.setdefault('shape','trace')
                        if not r.get('src','').strip() or not anchor.get('shape'):
                            raise ValueError('Missing source or shape for '+r['id'])
                        for k,v in [('minimum',max(13,round(page['canvas'][0]*.010))),
                                    ('maximum',max(22,round(page['canvas'][0]*.018))),('pad',2),('gap',3)]:
                            anchor.setdefault(k,v)
                    if r.get('action')=='keep' and anchor.get('box'):
                        anchor.setdefault('zone',anchor['box'])
                    row['regions'].append(r['id'])
                    row['anchors'][r['id']]=anchor
                    page['regions'].append(r)
                if not page['regions'] and not row.get('pass_reason'):
                    raise ValueError('Explain any silent page')
            validate(saved,'build')
            put(path,saved)
            return dict(mapped=sorted(seen))
        if args.stage in ('pack','verify'):
            if getattr(args,'complete',False):
                require_complete(coverage(root,doc,prefix))
            if pending:
                raise ValueError('Missing translations')
            if args.stage=='verify':
                return verify_reader(args.output.resolve(),approved_outputs(root,doc,prefix))
            return release(root,doc,prefix,args.output.resolve())
        if args.stage=='approve-set':
            import compose
            approvals=read(args.input)
            if not isinstance(approvals,dict) or not approvals:
                raise ValueError('Supply only reviewed page IDs and their exact approval tokens')
            by_id={p['id']:i for i,p in enumerate(doc['pages'])}
            for pid,value in approvals.items():
                i=by_id.get(pid)
                if i is None or doc['inventory'][i].get('verified') is not True:
                    raise ValueError('Unknown or unverified page '+pid)
                proof=compose.receipt(root,common_job(doc,i),prefix)
                if not proof or proof['approval']!=value:
                    raise ValueError('No approvals saved. Check current proof for '+pid)
                saved['inventory'][i]['approved']=value
            put(path,saved)
            return dict(approved_count=len(approvals))
        if args.stage=='approve':
            import compose
            i=[p['id'] for p in doc['pages']].index(args.id)
            job=common_job(doc,i)
            proof=compose.receipt(root,job,prefix)
            if not proof or proof['approval']!=args.token:
                raise ValueError('Missing, failed, changed or stale proof')
            saved['inventory'][i]['approved']=args.token
            put(path,saved)
            return dict(approved=args.id)
        ids=selected(doc,args.pages)
        if args.stage=='extract' and not args.refresh:
            approved={r['id'] for r in doc['inventory'] if r.get('approved')}
            ids=[pid for pid in ids if pid not in approved]
        return execute(args.stage,root,doc,ids,args.workers,args.refresh,prefix)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    actions=p.add_subparsers(dest='stage',required=True)
    actions.add_parser('doctor')
    init=actions.add_parser('init')
    init.add_argument('archive',type=Path)
    init.add_argument('project',type=Path)
    init.add_argument('--font',type=Path)
    init.add_argument('--order',choices=['natural','archive'],default='natural')
    for stage in ['extract','prepare','prefetch','preflight','build']:
        cmd=actions.add_parser(stage)
        cmd.add_argument('project',type=Path)
        cmd.add_argument('--pages')
        cmd.add_argument('--workers',type=int,choices=range(1,9),default=None)
        cmd.add_argument('--refresh',action='store_true')
        if stage in ('prepare','prefetch'):
            cmd.add_argument('--limit',type=int,choices=range(1,11),default=5)
    actions.add_parser('coverage').add_argument('project',type=Path)
    actions.add_parser('status').add_argument('project',type=Path)
    draft=actions.add_parser('draft')
    draft.add_argument('project',type=Path)
    draft.add_argument('output',type=Path)
    draft.add_argument('--pages')
    story=actions.add_parser('story')
    story.add_argument('project',type=Path)
    story.add_argument('input',type=Path)
    mapping=actions.add_parser('map')
    mapping.add_argument('project',type=Path)
    mapping.add_argument('input',type=Path)
    multi=actions.add_parser('approve-set')
    multi.add_argument('project',type=Path)
    multi.add_argument('input',type=Path)
    approve=actions.add_parser('approve')
    approve.add_argument('project',type=Path)
    approve.add_argument('id')
    approve.add_argument('token')
    for stage in ('pack','verify'):
        release_cmd=actions.add_parser(stage)
        release_cmd.add_argument('project',type=Path)
        release_cmd.add_argument('output',type=Path)
        release_cmd.add_argument('--complete',action='store_true',help='Require all items translated, no keeps and current visual approval on every page')
    try:
        result=run(p.parse_args())
    except (OSError,ImportError,ValueError,TypeError,KeyError,IndexError,RuntimeError,AttributeError,zipfile.BadZipFile) as exc:
        p.error(str(exc))
    print(pack(result))
    return int(any(result.get(k) for k in ('failed','review','missing')))

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
