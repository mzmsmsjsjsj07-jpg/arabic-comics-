"""Resumable OpenCode comic batches. Local work only, no API credentials."""
import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from write_lock import exclusive

ROOT=Path(__file__).resolve().parent
for name in ['OMP_THREAD_LIMIT','OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS']:
    os.environ[name]='1'


def pack(obj):
    return json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'))


def token(obj):
    return hashlib.sha256(pack(obj).encode()).hexdigest()


def unique(pairs):
    obj={}
    for key,value in pairs:
        if key in obj:
            raise ValueError('Duplicate JSON key: '+key)
        obj[key]=value
    return obj


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'),object_pairs_hook=unique)


def put(path,obj):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,mode='w',encoding='utf-8',delete=False) as f:
        f.write(pack(obj))
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name,path)


def filekey(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):
            h.update(block)
    return h.hexdigest()


def validate(doc,stage):
    rows=doc['inventory']
    pages=doc['pages']
    def ids(seq):
        values=[r['id'] for r in seq]
        if any(not isinstance(k,str) or not k.strip() for k in values) or len(values)!=len(set(values)):
            raise ValueError('Use unique string IDs within each scope')
        return values
    if not pages or ids(rows)!=ids(pages):
        raise ValueError('Page IDs must match the independent inventory in order')
    for row,p in zip(rows,pages):
        if sorted(ids(p['regions']))!=sorted(row['regions']):
            raise ValueError('Check inventory coverage for '+p['id'])
        if stage not in ('qa','build','pack'):
            by_id={r['id']:r for r in p['regions']}
            p['regions']=[by_id[key] for key in row['regions']]
        for r in p['regions']:
            if r.get('action','translate') not in ('translate','review','keep'):
                raise ValueError('Invalid action in '+p['id'])


def page_context(doc,row,p):
    # A named listener can expose an incorrect cast assignment. Retain their
    # vocabulary for QA even when the assigned participant has another ID.
    import qa
    refs=set()
    for obj in [*row.get('turns',{}).values(),*row.get('anchors',{}).values(),*p['regions']]:
        refs.update(obj[k] for k in ('speaker','addressee') if obj.get(k))
    text=qa.clean(pack([p.get('scene'),[(r.get('src'),r.get('context')) for r in p['regions']]]))
    ar=qa.clean(' '.join(r.get('ar','') for r in p['regions']))
    cast={k:v for k,v in doc.get('cast',{}).items() if k in refs or any(
          qa.clean(alias) in ar for alias in v.get('vocatives',[]))}
    terms={k:v for k,v in doc.get('glossary',{}).items() if qa.clean(k) in text}
    return cast,terms

def restore(doc,state,journal=None):
    if journal is None:
        from longbook import read_saved
        journal=read_saved(state)
    legacy=(state/'translations').is_dir()
    # Cache the text independently of rendering. IDs alone are never cache keys.
    common=token([doc.get(k) for k in ('cast','glossary','revision','style')])
    pending=[]
    scope=doc.get('translation_scope','book')
    if scope not in ('book','page'):
        raise ValueError('translation_scope must be book or page')
    if doc.get('story'):
        import story
        lookup=dict(doc,_story_order={p['id']:i for i,p in enumerate(doc['pages'])})
    for i,(row,p) in enumerate(zip(doc['inventory'],doc['pages'])):
        notes=story.select(lookup,row,p,i) if doc.get('story') else {}
        if scope=='page':
            cast,terms=page_context(doc,row,p)
            common=token(['page',cast,terms,doc.get('revision'),doc.get('style')])
        chapter=p.get('chapter','')
        if row.get('verified') is False:
            continue
        items=[]
        for r in p['regions']:
            if r.get('action','translate')!='translate' or r.get('ar','').strip():
                continue
            rid=r['id']
            a=row.get('anchors',{}).get(rid,{})
            turn=row.get('turns',{}).get(a.get('turn',r.get('turn')),{})
            src=r.get('src','').strip()
            meta={k:r.get(k,a.get(k,turn.get(k))) for k in ('speaker','addressee','address','kind','style')}
            meta={k:v for k,v in meta.items() if v}
            key=token([common,chapter,p['id'],rid,src,meta,p.get('scene'),r.get('context')])
            # Reuse 2.7 keys for unchanged plain projects. Bind new work to actual inputs.
            if p.get('source_hash') or a.get('turn') or r.get('turn'):
                key=token([key,p.get('source_hash'),a.get('turn',r.get('turn')),turn])
            if notes:
                relevant={k:e for k,e in notes.items() if e['kind']!='correction' or story.matches(e,r,row)}
                if relevant:
                    key=token([key,relevant])
            if key in journal:
                r['ar']=journal[key]
                continue
            saved=state/'translations'/(key+'.json')
            if legacy and saved.exists():
                try:
                    value=read(saved)
                    if not isinstance(value,dict) or not isinstance(value.get('ar'),str):
                        value={}
                except (ValueError,OSError):
                    value={}
                if not value:
                    print('Unreadable checkpoint '+p['id']+'/'+rid+' scheduled again',file=sys.stderr)
                if value.get('key')==key and value.get('ar','').strip():
                    r['ar']=value['ar']
                    continue
            items.append(dict(id=rid,key=key,src=src,context=r.get('context',''),**meta))
        if items:
            pending.append(dict(id=p['id'],chapter=chapter,scene=p.get('scene',''),regions=items))
    return pending


def batch(doc,pending,limit):
    if not pending:
        return dict(pages=[],remaining=0)
    chosen=[]
    length=0
    cap=doc.get('batch_chars',7500)
    if type(cap)!=int or cap<1:
        raise ValueError('Invalid batch_chars')
    positions={p['id']:i for i,p in enumerate(doc['pages'])}
    for item in pending:
        if item['chapter']!=pending[0]['chapter'] or len(chosen)>=limit:
            break
        if any(not r['src'] for r in item['regions']):
            raise ValueError('Resolve missing OCR or mark review on '+item['id'])
        size=len(pack(item).encode('utf8'))-sum(len(r['key']) for r in item['regions'])
        if chosen and (length+size>cap or positions[item['id']]!=positions[chosen[-1]['id']]+1):
            break
        chosen.append(item)
        length+=size
    text=' '.join(r['src'] for p in chosen for r in p['regions']).casefold()
    terms={k:v for k,v in doc.get('glossary',{}).items() if k.casefold() in text}
    names={r.get(k) for p in chosen for r in p['regions'] for k in ('speaker','addressee')}
    cast={k:v for k,v in doc.get('cast',{}).items() if k in names}
    ids=[p['id'] for p in doc['pages']]
    start=ids.index(chosen[0]['id'])
    context=[]
    if start and doc['inventory'][start-1].get('verified') is not False and doc['pages'][start-1].get('chapter','')==chosen[0]['chapter']:
        context=[[r.get('src',''),r.get('ar','')] for r in doc['pages'][start-1]['regions'][-2:]]
    compact=[dict(p,regions=[{k:v for k,v in r.items() if k!='key' and v} for r in p['regions']]) for p in chosen]
    prior={p['id']:[{k:r.get(k,'') for k in ('id','src','ar')} for r in p['regions']
                    if r.get('ar')] for p in doc['pages'][start:start+len(chosen)]}
    prior={k:v for k,v in prior.items() if v}
    stop=start+len(chosen)
    following=[]
    if stop<len(ids) and doc['pages'][stop].get('chapter','')==chosen[0]['chapter'] and doc['inventory'][stop].get('verified') is not False:
        following=[[r.get('src',''),r.get('ar','')] for r in doc['pages'][stop]['regions'][:2]]
    return dict(batch=token([chosen,context,prior,following,cast,terms])[:24],pages=compact,
                previous=context,following=following,accepted=prior,glossary=terms,
                cast=cast,style=doc.get('style',''),remaining=len(pending))


def save(doc,state,pending,limit,answer,keep_valid=False):
    request=batch(doc,pending,limit)
    if not pending or answer['batch']!=request['batch']:
        raise ValueError('Stale or mismatched batch. Request next again.')
    table={p['id']:{r['id']:r for r in p['regions']} for p in pending[:len(request['pages'])]}
    pages=answer.get('pages')
    if not isinstance(pages,dict) or not pages or not set(pages).issubset(table):
        raise ValueError('Missing or unexpected page IDs. Request next again.')
    if not keep_valid:
        return save_checked(doc,state,table,pages)
    # Verify the token and outer page IDs once. Saving a page changes the next batch.
    saved=[]
    review={}
    count=0
    for pid,values in pages.items():
        try:
            count+=save_checked(doc,state,table,{pid:values})['saved_regions']
            saved.append(pid)
        except ValueError as exc:
            review[pid]=str(exc)
    return dict(saved_pages=len(saved),saved_regions=count,saved_ids=saved,review=review,
                remaining_pages=len(pending)-len(saved),next_action='run next again')

def save_checked(doc,state,table,pages,sink=None):
    writes=[]
    for pid,translated in pages.items():
        if not isinstance(translated,dict) or set(translated)!=set(table[pid]):
            raise ValueError('Return precisely the requested IDs for '+pid+' '+pack(sorted(table[pid])))
        for rid,value in translated.items():
            if not isinstance(value,str) or not value.strip():
                raise ValueError('Empty reply '+pid+'/'+rid)
            import re,qa
            if (re.search(r'[\u202a-\u202e\ufffd]',value) or
                (any(c.isalpha() for c in table[pid][rid]['src']) and not qa.arabic(value))):
                raise ValueError('Invalid Arabic reply '+pid+'/'+rid)
            key=table[pid][rid]['key']
            writes.append((state/'translations'/(key+'.json'),dict(key=key,ar=value.strip())))
    if not writes:
        raise ValueError('No pages submitted')
    # Never memoize a known wrong speaker or listener form. Check the entire
    # submitted subset before touching any translation checkpoint.
    import agreement
    problems=[]
    for row,page in zip(doc['inventory'],doc['pages']):
        pid=page['id']
        if pid not in pages:
            continue
        sent=pages[pid]
        trial=dict(page,regions=[dict(r,ar=sent[r['id']]) for r in page['regions'] if r['id'] in sent])
        def warn(level,code,key='',detail=None):
            problems.append(dict(page=pid,region=key,code=code,detail=detail))
        agreement.audit(doc,row,trial,warn)
    if problems:
        raise ValueError('Check dialogue before saving: '+pack(problems))
    if sink:
        sink(writes)
    elif (state/'longbook.sqlite3').exists():
        import longbook
        longbook.save_external(state,writes)
    else:
        for path,obj in writes:
            put(path,obj)
    return dict(saved_regions=len(writes),saved_pages=len(pages))


def run(job):
    stage,doc,folder,checkpoint,prefix,refresh=job
    start=time.monotonic()
    page=doc['pages'][0]
    keys={'letter':['original'],'ocr':['original'],'scan':['original','output'],'qa':['original','output','cleaned','mask','source_ink','target_ink','protected','letter_alpha']}[stage]
    hashes={}
    for key in keys:
        if not page.get(key):
            continue
        path=(folder/page[key]).resolve()
        if not path.is_relative_to(folder):
            raise ValueError('Use project-relative inputs')
        hashes[key]=filekey(path)
    if stage in ('letter','qa') and doc['inventory'][0].get('verified') is False:
        raise ValueError('Verify source inventory first')
    if stage=='letter':
        fonts=set()
        for obj in [doc,*doc['inventory'][0].get('anchors',{}).values()]:
            for name in [obj.get('font_file'),*obj.get('fallback_fonts',[])]:
                if name:
                    fonts.add(str(folder/name))
        data=[doc,[(name,filekey(Path(name)) if Path(name).is_file() else None) for name in sorted(fonts)]]
    elif stage=='scan':
        data=hashes
    elif stage=='ocr':
        data=[doc['inventory'],[(r['id'],r.get('src')) for r in page['regions']],hashes]
    else:
        data=[doc,hashes]
    stamp=token([prefix,stage,data])
    if stage=='ocr':
        import shutil
        stamp=token([stamp,shutil.which('tesseract')])
    if not refresh and checkpoint.exists():
        try:
            previous=read(checkpoint)
            if previous['stamp']==stamp:
                if stage!='letter' or (not previous['count'] and checkpoint.with_suffix('.png').is_file()
                        and filekey(checkpoint.with_suffix('.png'))==previous.get('png_hash')):
                    return previous['count'],True,0.
        except (KeyError,ValueError):
            pass
    png_hash=None
    if stage=='letter':
        import letter
        from PIL import Image
        result,alpha=letter.typeset(doc,folder)
        count=len(result['issues'])
        if alpha is not None and result['ready']:
            checkpoint.parent.mkdir(parents=True,exist_ok=True)
            h,w=alpha.shape
            image=Image.new('RGBA',(w,h),(0,0,0,0))
            image.putalpha(Image.fromarray(alpha))
            with tempfile.NamedTemporaryFile(dir=checkpoint.parent,delete=False) as f:
                image.save(f,format='PNG')
            dest=checkpoint.with_suffix('.png')
            os.replace(f.name,dest)
            png_hash=filekey(dest)
        else:
            count=max(1,count)
    elif stage=='qa':
        import qa
        result=qa.check(doc,folder)
        count=len(result['issues'])
    elif stage=='ocr':
        import source_check
        result=source_check.audit(folder/page['original'],doc)
        count=len(result['issues'])
    else:
        if page.get('original'):
            import paired
            result=paired.compare(folder/page['original'],folder/page['output'])
        else:
            import scan_book
            result=scan_book.scan(folder/page['output'])
        count=len(result['findings'])
    elapsed=time.monotonic()-start
    if stage=='ocr' and any(i['code']=='ocr_unavailable' for i in result['issues']):
        stamp=None
    put(checkpoint,dict(page=page['id'],stamp=stamp,count=count,png_hash=png_hash,seconds=round(elapsed,3),report=result))
    return count,False,elapsed


def parallel(doc,folder,state,stage,workers,refresh):
    if stage in ('letter','qa') and any(not r.get('ar','').strip() and r.get('action','translate')=='translate'
                           for p in doc['pages'] for r in p['regions']):
        raise ValueError('Missing translations. Run next or mark uncertain regions for review.')
    import importlib.metadata as md
    deps=[]
    for package in ['Pillow','scipy','numpy','fonttools']:
        try:
            deps.append(md.version(package))
        except md.PackageNotFoundError:
            deps.append(None)
    prefix=token([deps,sys.version,doc.get('engine_revision'),[filekey(f) for f in sorted(ROOT.glob('*.py'))]])
    common={k:v for k,v in doc.items() if k not in ('pages','inventory')}
    jobs=[]
    for row,page in zip(doc['inventory'],doc['pages']):
        ck=state/stage/(token(page['id'])[:24]+'.json')
        one=dict(common,inventory=[row],pages=[page])
        if 'canvas' in page:
            one['canvas']=page['canvas']
        jobs.append((stage,one,folder,ck,prefix,refresh))
    n=len(jobs)
    started=time.monotonic()
    attention={}
    failed={}
    reused=0
    workers=min(workers,n)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        future={pool.submit(run,j):j for j in jobs}
        for i,f in enumerate(as_completed(future),1):
            j=future[f]
            pid=j[1]['pages'][0]['id']
            try:
                count,hit,seconds=f.result()
                reused+=int(hit)
                if count:
                    attention[pid]=dict(count=count,report=str(j[3]))
            except Exception as e:
                failed[pid]=str(e)
            avg=(time.monotonic()-started)/i
            print(f'{stage} {i}/{n} | cached {reused} | {avg:.2f} s/page | ETA {avg*(n-i):.1f}s',
                  file=sys.stderr,flush=True)
    wall=time.monotonic()-started
    summary=dict(stage=stage,pages=n,workers=workers,cached=reused,seconds=round(wall,3),
                 seconds_per_page=round(wall/n,3),review=attention,failed=failed)
    if stage=='letter':
        index={j[1]['pages'][0]['id']:str(j[3].with_suffix('.png')) for j in jobs
               if j[1]['pages'][0]['id'] not in failed and j[1]['pages'][0]['id'] not in attention}
        put(state/'layers.json',index)
        summary['layers']=str(state/'layers.json')
    put(state/(stage+'-summary.json'),summary)
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['ocr','next','save','export','letter','qa','scan'])
    parser.add_argument('manifest',type=Path)
    parser.add_argument('--reply',type=Path)
    parser.add_argument('--keep-valid',action='store_true',help='Save only complete valid pages from a mixed batch')
    parser.add_argument('--workers',type=int,choices=range(1,9),default=4)
    parser.add_argument('--batch',type=int,choices=range(1,11),default=10)
    parser.add_argument('--refresh',action='store_true')
    args=parser.parse_args()
    if args.keep_valid and args.stage!='save':
        parser.error('Use --keep-valid with save')
    path=args.manifest.resolve()
    folder=path.parent
    state=folder/'.comic-turbo'/path.name
    try:
        with exclusive(state):
            doc=read(path)
            validate(doc,args.stage)
            pending=restore(doc,state)
            blocked=[row['id'] for row in doc['inventory'] if row.get('verified') is False]
            unresolved={p['id']:[r['id'] for r in p['regions'] if r.get('action')=='review']
                        for p in doc['pages'] if any(r.get('action')=='review' for r in p['regions'])}
            if args.stage=='next':
                result=batch(doc,pending,args.batch)
                if blocked:
                    result['awaiting_inventory']=blocked
                if unresolved:
                    result['unresolved']=unresolved
                if not pending and (unresolved or blocked):
                    result['review']=sorted(set(blocked)|set(unresolved))
            elif args.stage=='save':
                if not args.reply:
                    raise ValueError('Supply --reply')
                result=save(doc,state,pending,args.batch,read(args.reply),args.keep_valid)
            elif args.stage=='export':
                if pending or blocked or unresolved:
                    raise ValueError('Resolve pending translations, inventory and review regions before export')
                dest=folder/(path.stem+'.translated-'+token(doc)[:12]+'.json')
                if dest.exists() and read(dest)!=doc:
                    raise ValueError('Export destination modified. Keep existing work.')
                if not dest.exists():
                    put(dest,doc)
                result=dict(export=str(dest),pages=len(doc['pages']),status='draft')
            else:
                result=parallel(doc,folder,state,args.stage,args.workers,args.refresh)
    except (KeyError,ValueError,TypeError,AttributeError,OSError) as exc:
        parser.error(str(exc))
    print(pack(result))
    return int(bool(result.get('review') or result.get('failed')))


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
