"""Compact OpenCode translation loop. No network, provider changes or automatic approval."""
import argparse
import adaptive
import sys
from pathlib import Path

import qa
import turbo
from write_lock import exclusive

FIELDS=('speaker','addressee','address','kind','style')
EDITORIAL={'check_numbers','check_negation','punctuation','latin_text','repeated_word',
           'same_translation','possible_merged_reply','check_term'}
BLOCKING={'interruption_lost','cry_punctuation_lost','empty_translation','encoding_or_bidi_override',
          'pre_shaped_text','no_arabic_letters','obligation_vs_prohibition','source_unverified'}
MAX_TRIES=2


def sizes(doc):
    limits=(doc.get('fast_pages',10),doc.get('fast_items',108),doc.get('batch_chars',7500))
    for n,hi in zip(limits,(20,150,32000)):
        if type(n)!=int or not 1<=n<=hi:
            raise ValueError('Check fast_pages (1-20), fast_items (1-150) and batch_chars (1-32000)')
    return limits


def lesson(p,item):
    # Only exact recurring dialogue in the same context receives an advisory example.
    return turbo.token([p.get('chapter'),p.get('scene'),item.get('context'),item['src'],
                        [item.get(k) for k in FIELDS]])

def make_plan(doc,pending,failures):
    max_pages,max_items,budget=sizes(doc)
    pages=doc['pages']
    order={p['id']:i for i,p in enumerate(pages)}
    todo={p['id']:{r['id']:r for r in p['regions']} for p in pending}
    waiting=[r['id'] for r in doc['inventory'] if r.get('verified') is False]
    waiting_set=set(waiting)
    issues={}
    eligible=[]
    total=0
    for p in pages:
        pid=p['id']
        if pid in waiting_set:
            continue
        ready=[]
        for r in p['regions']:
            rid=r['id']
            if r.get('action')=='review':
                issues.setdefault(pid,{})[rid]=['review_source']
            if r.get('action','translate')!='translate':
                continue
            total+=1
            item=todo.get(pid,{}).get(rid)
            if not item:
                continue
            err=failures.get(item['key'],{})
            if not item['src']:
                issues.setdefault(pid,{})[rid]=['missing_source']
            elif err.get('tries',0)>=MAX_TRIES:
                issues.setdefault(pid,{})[rid]=err['codes']
            else:
                ready.append(item)
        if ready:
            eligible.append((p,ready))
    left=sum(len(p['regions']) for p in pending)
    progress=dict(text_saved=total-left,text_mapped=total,pending_text=left,
                  pending_pages=len(pending),inventory_left=len(waiting),
                  held=sum(len(v) for v in issues.values()))
    if waiting:
        progress['next_inventory']=waiting[0]
    result=dict(progress=progress)
    if not eligible:
        result.update(stage='review' if issues or waiting else 'text_done')
        if issues:
            result['held']=issues
        return result,{}
    chapter=eligible[0][0].get('chapter','')
    frames=[]
    roles=[]
    slots={}
    retry={}
    lessons=failures.get('_lessons',{})
    hints={}
    used=0
    last_index=None
    # Prefer whole pages. Split only a dense first page, keeping adjacent context.
    for p,items in eligible:
        pid=p['id']
        pos=order[pid]
        if (len(frames)>=max_pages or p.get('chapter','')!=chapter or
                (last_index is not None and pos!=last_index+1)):
            break
        frame=dict(page=pid,lines=[])
        if p.get('scene'):
            frame['scene']=p['scene']
        before=len(roles)
        cost=len(turbo.pack(frame).encode())
        cut=False
        for item in items:
            role=[item.get(k,'') for k in FIELDS]
            if role not in roles:
                roles.append(role)
                cost+=len(turbo.pack(role).encode())
            slot=str(len(slots)+len(frame['lines'])+1)
            line=[slot,roles.index(role),item['src']]
            if item.get('context'):
                line.append(item['context'])
            err=failures.get(item['key'])
            cost+=len(turbo.pack(line).encode())+1
            if err:
                cost+=len(turbo.pack(err).encode())
            if (used+cost>budget or int(slot)>max_items) and int(slot)>1:
                cut=True
                if len(roles)>before and roles[-1] not in [roles[q[1]] for q in frame['lines']]:
                    roles.pop()
                break
            frame['lines'].append(line)
        if cut and frames:
            del roles[before:]
            break
        frames.append(frame)
        for line,item in zip(frame['lines'],items):
            slot=line[0]
            slots[slot]=(pid,item)
            if lessons and lesson(p,item) in lessons:
                hints[slot]=lessons[lesson(p,item)]
            if item['key'] in failures:
                retry[slot]=failures[item['key']]
        used+=cost
        last_index=pos
        if cut:
            break
    selected={(pid,r['id']) for pid,r in slots.values()}
    # Reference turns outside the request provide continuity at a page split or a retry.
    context=[]
    first=order[frames[0]['page']]
    for i in range(max(0,first-1),min(len(pages),last_index+2)):
        p=pages[i]
        if p.get('chapter','')!=chapter or doc['inventory'][i].get('verified') is False:
            continue
        indices=[j for j,r in enumerate(p['regions']) if (p['id'],r['id']) in selected]
        if i<first:
            around=range(max(0,len(p['regions'])-2),len(p['regions']))
        elif i>last_index:
            around=range(min(2,len(p['regions'])))
        else:
            around=sorted({j+d for j in indices for d in (-2,-1,1,2)
                           if 0<=j+d<len(p['regions'])} - set(indices))
        for j in around:
            r=p['regions'][j]
            if r.get('src') and r.get('action','translate')=='translate':
                context.append([p['id'],j+1,r['src'],r.get('ar','')])
        if indices and len(indices)!=len(p['regions']):
            frames[i-first]['positions']=[j+1 for j in indices]
    refs={v for role in roles for v in role[:2] if v}
    text=qa.clean(turbo.pack([frames,context]))
    terms={k:v for k,v in doc.get('glossary',{}).items() if qa.clean(k) in text}
    cast={k:v for k,v in doc.get('cast',{}).items() if k in refs or qa.clean(k) in text}
    task=dict(chapter=chapter,pages=frames,roles=roles)
    for k,v in [('cast',cast),('glossary',terms),('style',doc.get('style')),
                ('near',context),('repair',retry),('examples',hints)]:
        if v:
            task[k]=v
    if doc.get('story'):
        import story
        story.attach(doc,task,order)
    binding=[[slot,pid,r['id'],r['key']] for slot,(pid,r) in slots.items()]
    task['batch']=turbo.token(['fast-1',task,binding,doc.get('require_address')])[:24]
    result.update(stage='translate',task=task)
    return result,slots


def screen(doc,slots,values):
    """Check the new lines in page context, before any translation is checkpointed."""
    import agreement
    by_page={}
    problems={}
    def fail(slot,code):
        errors=problems.setdefault(slot,[])
        if code not in errors:
            errors.append(code)
    for slot,(pid,item) in slots.items():
        value=values.get(slot)
        if not isinstance(value,str) or not value.strip():
            fail(slot,'missing_arabic')
            continue
        if any(0xd800<=ord(c)<=0xdfff or (ord(c)<32 and c not in '\n\t\r') for c in value):
            fail(slot,'invalid_unicode')
            continue
        by_page.setdefault(pid,{})[item['id']]=slot
    for i,(row,p) in enumerate(zip(doc['inventory'],doc['pages'])):
        pid=p['id']
        mapping=by_page.get(pid)
        if not mapping:
            continue
        if doc.get('story'):
            import story
            notes=story.select(doc,row,p,i+doc.get('_offset',0))
            for r in p['regions']:
                slot=mapping.get(r['id'])
                if slot:
                    for code in story.violations(notes,row,dict(r,ar=values[slot])):
                        fail(slot,code)
        regions=[]
        for r in p['regions']:
            slot=mapping.get(r['id'])
            if slot:
                regions.append(dict(r,ar=values[slot].strip()))
            elif r.get('ar') and r.get('action','translate')=='translate':
                regions.append(r)
        def report(level,code,key='',detail=None):
            if key in mapping:
                fail(mapping[key],code)
        trial=dict(p,regions=regions)
        agreement.audit(doc,row,trial,report)
        # Run the existing linguistic rules, without rendering or requiring a panel map.
        lines=[{k:r[k] for k in ('id','src','ar')} for r in regions]
        scope=dict(inventory=[dict(id=pid,regions=[r['id'] for r in lines])],
                   pages=[dict(id=pid,regions=lines)],glossary=doc.get('glossary',{}))
        for issue in qa.check(scope,Path('.'))['issues']:
            code=issue['code']
            if code not in EDITORIAL|BLOCKING:
                continue
            rid=issue['region']
            if code=='same_translation' and rid not in mapping:
                rid=issue['detail']
            if rid in mapping:
                fail(mapping[rid],code)
        for r in regions:
            if r['id'] in mapping and row.get('anchors',{}).get(r['id'],{}).get('style')=='cry':
                if '!' in r['src'] and '!' not in r['ar']:
                    fail(mapping[r['id']],'cry_punctuation_lost')
    return problems


def accept(doc,state,plan,slots,reply,failures,sink=None):
    if not slots or not isinstance(reply,dict) or set(reply)!={'batch','ar'} or reply['batch']!=plan['task']['batch']:
        raise ValueError('Stale or invalid batch. Read the current task before submitting a new reply.')
    values=reply['ar']
    if not isinstance(values,dict) or not values or set(values)-set(slots):
        raise ValueError('Use only the requested slot IDs. No changes made.')
    problems=screen(doc,slots,values)
    table={}
    pages={}
    updated=dict(failures)
    pages_by_id={p['id']:p for p in doc['pages']}
    for slot,(pid,item) in slots.items():
        rid,key=item['id'],item['key']
        if slot in problems:
            old=values.get(slot,'')
            entry=dict(tries=failures.get(key,{}).get('tries',0)+1,codes=problems[slot])
            if isinstance(old,str) and 'invalid_unicode' not in problems[slot] and old.strip():
                entry['previous']=old[:350]
            if failures.get(key,{}).get('revision'):
                entry['revision']=failures[key]['revision']
            updated[key]=entry
        else:
            table.setdefault(pid,{})[rid]=item
            pages.setdefault(pid,{})[rid]=values[slot]
            fixed=updated.pop(key,None)
            if fixed and fixed.get('previous') and fixed['previous']!=values[slot].strip():
                examples=updated.setdefault('_lessons',{})
                examples[lesson(pages_by_id[pid],item)]=dict(ar=values[slot].strip()[:300],avoid=fixed['codes'])
                if len(examples)>128:
                    examples.pop(next(iter(examples)))
    if pages:
        turbo.save_checked(doc,state,table,pages,sink=sink)
    if sink is None:
        turbo.put(state/'fast-repair.json',updated)
    return dict(saved=len(slots)-len(problems),flagged=len(problems)),updated,pages


def step(path,reply=None,retry=False,status=False,profile=None,smaller=False,reindex=False):
    state=path.parent/'.comic-turbo'/path.name
    with exclusive(state):
        import longbook
        doc=None if (state/longbook.DB).exists() else turbo.read(path)
        if doc is None or len(doc['pages'])>=longbook.THRESHOLD or reindex:
            return longbook.process(path,state,reply,retry,status,profile,smaller,reindex)
        turbo.validate(doc,'next')
        pending=turbo.restore(doc,state)
        record=state/'fast-repair.json'
        failures=turbo.read(record) if record.exists() else {}
        if retry:
            current={r['key'] for p in pending for r in p['regions']}
            import uuid
            for key in current & failures.keys():
                if failures[key]['tries']>=MAX_TRIES:
                    failures[key]=dict(failures[key],tries=0,revision=uuid.uuid4().hex[:12])
            turbo.put(record,failures)
        mode=adaptive.load(state,profile,smaller)
        plan,slots=adaptive.plan(doc,pending,failures,mode)
        if reply is not None:
            saved,failures,accepted=accept(doc,state,plan,slots,reply,failures)
            # The current writer already has the checked rows. No second cache walk.
            for p in doc['pages']:
                if p['id'] in accepted:
                    values=accepted[p['id']]
                    for r in p['regions']:
                        if r['id'] in values:
                            r['ar']=values[r['id']].strip()
            for p in pending:
                done=accepted.get(p['id'],{})
                p['regions']=[r for r in p['regions'] if r['id'] not in done]
            adaptive.update(state,mode,saved)
            plan,_=adaptive.plan(doc,[p for p in pending if p['regions']],failures,mode)
            plan['last']=saved
        if status and 'task' in plan:
            task=plan.pop('task')
            plan['chapter']=task['chapter']
            plan['next_pages']=[p['page'] for p in task['pages']]
        return plan


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest',type=Path)
    group=parser.add_mutually_exclusive_group()
    group.add_argument('--reply',type=Path)
    group.add_argument('--stdin',action='store_true')
    group.add_argument('--stream',action='store_true',help='Local UTF-8 JSON Lines adapter. Emit one request per checked response.')
    group.add_argument('--retry-held',action='store_true')
    group.add_argument('--status',action='store_true')
    group.add_argument('--reindex',action='store_true',help='Rebuild the long-book queue, retaining valid translations')
    group.add_argument('--profile',choices=list(adaptive.START))
    group.add_argument('--smaller',action='store_true')
    parser.add_argument('--prompt',action='store_true',help='Display a standalone text task')
    parser.add_argument('--wire',action='store_true',help='Compact numbered task for an instructed OpenCode agent')
    args=parser.parse_args()
    if args.wire and (args.prompt or args.stream):
        parser.error('Choose one transport')
    try:
        if args.stream:
            if args.prompt:
                raise ValueError('The stream protocol uses one JSON object per line')
            result=step(args.manifest.resolve())
            while True:
                adaptive.ahead(args.manifest.resolve(),result)
                print(turbo.pack(result),flush=True)
                if result['stage']!='translate':
                    return int(result['stage']=='review')
                raw=sys.stdin.buffer.readline()
                if not raw:
                    return 1
                reply=adaptive.decode(raw.decode('utf-8-sig'))
                if not isinstance(reply,dict):
                    raise ValueError('Expected a JSON reply object')
                result=step(args.manifest.resolve(),reply)
        value=None
        if args.reply or args.stdin:
            raw=args.reply.read_bytes() if args.reply else sys.stdin.buffer.read()
            value=adaptive.decode(raw.decode('utf-8-sig'))
            if not isinstance(value,dict):
                raise ValueError('Expected a JSON reply object')
        result=step(args.manifest.resolve(),value,args.retry_held,args.status,args.profile,args.smaller,args.reindex)
        if not args.status:
            adaptive.ahead(args.manifest.resolve(),result)
        if (args.prompt or args.wire) and 'task' in result:
            task=result.pop('task')
            print(turbo.pack(result),file=sys.stderr)
            print(adaptive.wire(task) if args.wire else adaptive.prompt(task))
        else:
            print(turbo.pack(result))
        return int(result['stage']=='review')
    except (OSError,KeyError,AttributeError,TypeError,ValueError,IndexError) as exc:
        parser.error(str(exc))


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
