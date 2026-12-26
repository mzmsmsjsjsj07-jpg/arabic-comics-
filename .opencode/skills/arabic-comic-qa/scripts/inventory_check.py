"""Local OCR assists a visual inventory. It cannot certify the source content."""
import re
import layout
from turbo import read,token


def evidence(root,p):
    path=root/'ocr'/(p['id']+'.json')
    if not path.exists():
        return None
    result=read(path)
    if result.get('source_hash')!=p['source_hash'] or result.get('page')!=p['id']:
        raise ValueError('Stale OCR evidence for '+p['id'])
    return result


def draft(root,doc,ids,out):
    if out.exists():
        raise ValueError('Choose a fresh draft path')
    proposals=[]
    for p,row in zip(doc['pages'],doc['inventory']):
        if p['id'] not in ids or row.get('verified') or row.get('regions'):
            continue
        ocr=evidence(root,p)
        if ocr is None:
            raise ValueError('Run extract first for '+p['id'])
        W,H=p['canvas']
        items=[]
        for hit in sorted(ocr['surfaces'],key=lambda i:(i['ink'][1],i['ink'][0])):
            # Only use the ink bounds. A tail can extend across a panel.
            x,y,r,b=hit['ink']
            pad=max(5,round(W*.006))
            box=[max(0,x-pad),max(0,y-pad),min(W,r+pad),min(H,b+pad)]
            item=dict(id='r%03d'%(len(items)+1),panel='UNASSIGNED',kind='bubble',
                      flat=False,shape='trace',src=hit['text'],box=box,
                      action='review',reason='Verify source, panel, split, turn, flatness and reading order')
            sx,sy=hit['seed']
            if box[0]<=sx<box[2] and box[1]<=sy<box[3]:
                item['seed']=[sx,sy]
            items.append(item)
        proposals.append(dict(id=p['id'],verified=False,items=items,panels={},turns={}))
    if not proposals:
        raise ValueError('No new pages to draft')
    import json
    with out.open('x',encoding='utf-8') as f:
        json.dump(proposals,f,ensure_ascii=False,indent=2)
    return dict(draft=str(out),pages=len(proposals),unverified_items=sum(len(m['items']) for m in proposals))


def missed(root,row,p):
    """Look for strong OCR words not covered by ANY source assignment, even on pass pages."""
    ocr=evidence(root,p)
    if ocr is None:
        return []
    areas=[]
    for key in row['regions']:
        a=row['anchors'][key]
        box=a.get('zone',a.get('source_box',a['box']))
        areas.append(layout.rect(box))
    notes=row.get('ocr_notes',{})
    issues=[]
    for word in ocr['words']:
        if word['confidence']<85 or not re.search('[a-zA-Z]{2}',word['text']):
            continue
        x,y,r,b=layout.rect(word['box'])
        size=(r-x)*(b-y)
        if any(max(0,min(r,u)-max(x,l))*max(0,min(b,v)-max(y,t))>=size*.6 for l,t,u,v in areas):
            continue
        ref=token([p['source_hash'],word])[:20]
        reason=notes.get(ref)
        if not isinstance(reason,str) or len(reason.strip())<8:
            issues.append(dict(code='unmapped_ocr_word',box=word['box'],word=word['text'],reference=ref))
    return issues


def compact_proposal(root,p):
    """Summarize candidates for review. Source, evidence and bounds bind each reference."""
    from turbo import filekey
    path=(root/p['original']).resolve()
    if not path.is_relative_to(root.resolve()) or filekey(path)!=p['source_hash']:
        raise ValueError('Changed page '+p['id'])
    ocr=evidence(root,p)
    if not ocr:
        raise ValueError('Extract first for '+p['id'])
    W,H=p['canvas']
    items=[]
    for i,hit in enumerate(sorted(ocr['surfaces'],key=lambda h:(h['ink'][1],h['ink'][0])),1):
        x,y,r,b=hit['ink']
        pad=max(5,round(W*.006))
        box=[max(0,x-pad),max(0,y-pad),min(W,r+pad),min(H,b+pad)]
        items.append(['r%03d'%i,box,hit['text']])
    result=dict(id=p['id'],ref=token(['compact-1',p['source_hash'],ocr,items])[:24],candidates=items)
    if ocr.get('warning'):
        result['ocr_warning']=ocr['warning']
    if 'readers' in ocr:
        result['readers']=ocr['readers']
    for key in ('unboxed','alternates'):
        if ocr.get(key):
            result[key]=[[w['box'],w['text'],w['confidence']] for w in ocr[key][:25]]
            result[key+'_total']=len(ocr[key])
    return result


def expand(root,page,m):
    """Use only explicitly reviewed source references, with one decision for each."""
    proposal=compact_proposal(root,page)
    if not m.get('verified') or m['ref']!=proposal['ref'] or proposal['id']!=m['id']:
        raise ValueError('Stale proposal or unverified map for '+m['id'])
    options={k:(box,src) for k,box,src in proposal['candidates']}
    skip=m.get('discard',{})
    if not isinstance(skip,dict) or not set(skip)<=set(options) or any(
            not isinstance(reason,str) or len(reason.strip())<8 for reason in skip.values()):
        raise ValueError('Explain each discarded false detection')
    seen=set(skip)
    expanded=[]
    for item in m['items']:
        if isinstance(item,list):
            if len(item) not in (3,4):
                raise ValueError('Expected [candidate,panel,kind,optional turn]')
            k,panel,kind,*turn=item
            item=dict(id=k,panel=panel,kind=kind)
            if turn:
                item['turn']=turn[0]
            if item['id'] not in options:
                raise ValueError('Unknown candidate')
        else:
            item=dict(item)
        k=item['id']
        if k in seen:
            raise ValueError('Duplicate or discarded proposal '+k)
        seen.add(k)
        if k in options:
            if item['kind'] not in ('bubble','balloon','caption','thought') or item.get('action','translate')!='translate':
                raise ValueError('Use a full manual map for keeps, art or unresolved regions')
            box,src=options[k]
            item.setdefault('box',box)
            item.setdefault('src',src)
            item.setdefault('flat',True)
            if item.get('flat') is not True or not item['src'].strip():
                raise ValueError('Correct source and confirm flatness for '+k)
        elif not item.get('box') or not item.get('src','').strip():
            raise ValueError('Added regions need a full record')
        expanded.append(item)
    if set(options)-seen:
        raise ValueError('Unreviewed proposals '+str(sorted(set(options)-seen)))
    return dict(m,items=expanded)
