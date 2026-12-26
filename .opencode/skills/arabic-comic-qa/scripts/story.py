"""Scoped story notes and reviewed corrections. Stored atomically with the manifest."""
import re
import qa,turbo

KINDS=('character','place','relation','event','term','voice','correction')

def merge(doc,records):
    if not isinstance(records,list) or not records:
        raise ValueError('Supply a nonempty array of story records')
    memory=doc.setdefault('story',{})
    order={p['id']:i for i,p in enumerate(doc['pages'])}
    seen=set()
    for entry in records:
        if not isinstance(entry,dict):
            raise ValueError('Expected a story record')
        key=entry['id']
        if not isinstance(key,str) or not key.strip() or key in seen:
            raise ValueError('Invalid or repeated story ID')
        seen.add(key)
        if entry.get('delete') is True:
            memory.pop(key)
            continue
        if (entry['kind'] not in KINDS or not 1<=len(entry['text'].strip())<=480 or
                any(k in entry and not isinstance(entry[k],str) for k in ('source','bad','speaker','addressee'))):
            raise ValueError('Check story kind and note length')
        start=order[entry['from']] if 'from' in entry else 0
        end=order[entry['until']] if 'until' in entry else len(order)-1
        if end<start:
            raise ValueError('Reversed page interval')
        for attr in ('actors','aliases'):
            a=entry.get(attr,[])
            if not isinstance(a,list) or not all(isinstance(v,str) and v.strip() for v in a):
                raise ValueError('Use arrays of actors or aliases')
        if entry['kind']=='correction':
            if not entry.get('source','').strip() or not qa.clean(entry.get('bad','')) or not re.search('[ء-ي]',entry['text']):
                raise ValueError('Supply exact source, rejected rendering and reviewed Arabic')
            if qa.clean(entry['bad'])==qa.clean(entry['text']):
                raise ValueError('Correction and rejected string match')
        if entry['kind'] in ('character','place','term') and (not entry.get('aliases') or not re.search('[ء-ي]',entry['text'])):
            raise ValueError('Add at least one source alias')
        memory[key]=dict(entry)
    if not memory:
        doc.pop('story',None)
    return sorted(seen)

def select(doc,row,p,position):
    if not doc.get('story'):
        return {}
    text=qa.clean(' '.join([p.get('scene','')]+[r.get('src','') for r in p['regions']]))
    refs={r[k] for r in [*row.get('turns',{}).values(),*row.get('anchors',{}).values(),*p['regions']]
          for k in ('speaker','addressee') if r.get(k)}
    order=doc.get('_story_order')
    if order is None:
        order={q['id']:i for i,q in enumerate(doc['pages'])}
    out={}
    for key,e in doc['story'].items():
        if ('from' in e and position<order[e['from']]) or ('until' in e and position>order[e['until']]):
            continue
        if 'chapter' in e and e['chapter']!=p.get('chapter',''):
            continue
        if e.get('actors') and refs.isdisjoint(e['actors']):
            continue
        if e.get('aliases') and not any(re.search(r'(?<!\w)'+re.escape(qa.clean(a))+r'(?!\w)',text) for a in e['aliases']):
            continue
        if e['kind']=='correction' and not any(matches(e,r,row) for r in p['regions']):
            continue
        out[key]=e
    return out

def matches(e,r,row):
    a=row.get('anchors',{}).get(r['id'],{})
    t=row.get('turns',{}).get(a.get('turn',r.get('turn')),{})
    return (qa.clean(r.get('src',''))==qa.clean(e['source']) and
            all(e[k]==r.get(k,a.get(k,t.get(k))) for k in ('speaker','addressee') if k in e))

def violations(notes,row,r):
    for e in notes.values():
        if e['kind']=='correction':
            if matches(e,r,row) and qa.clean(e['bad'])==qa.clean(r.get('ar','')):
                yield 'known_bad_translation'
        elif e['kind'] in ('term','place','character'):
            if any(re.search(r'(?<!\w)'+re.escape(qa.clean(a))+r'(?!\w)',qa.clean(r.get('src',''))) for a in e['aliases']):
                if qa.clean(e['text']) not in qa.clean(r.get('ar','')):
                    yield 'story_term'

def attach(doc,task,order):
    if not doc.get('story'):
        return
    found={}
    for frame in task['pages']:
        i=order[frame['page']]
        p=doc['pages'][i]
        for key,e in select(doc,doc['inventory'][i],p,i+doc.get('_offset',0)).items():
            label=[e['kind'],e.get('aliases') or e.get('source') or e.get('actors') or key,e['text']]
            if e['kind']=='correction':
                label.append({k:e[k] for k in ('speaker','addressee') if k in e})
            found.setdefault(key,[label,[]])[1].append(p['id'])
    budget=doc.get('_context_bytes',1600)
    notes=[]
    for label,ids in sorted(found.values(),key=lambda v:v[0][0] not in ('correction','term','place','character')):
        if len(ids)!=len(task['pages']):
            label.append(ids)
        cost=len(turbo.pack(label).encode())
        if cost<=budget or label[0] in ('correction','term','place','character'):
            notes.append(label)
            budget-=cost
    if notes:
        task['memory']=notes
