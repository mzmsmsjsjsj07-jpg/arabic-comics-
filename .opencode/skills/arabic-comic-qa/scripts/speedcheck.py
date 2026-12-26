"""Reproducible dry run of scheduling and message volume. No provider timing."""
import copy
import json
import tempfile
from pathlib import Path
import fast,turbo

SAMPLES=[
    ('Do you remember the old lighthouse?', 'أتذكرين المنارة القديمة؟'),
    ('We have to get there before dawn.', 'علينا الوصول قبل الفجر.'),
    ('Wait for me by the stairs!', 'انتظريني عند الدرج!'),
    ('What about the boat?', 'وماذا عن القارب؟'),
    ('The tide is already rising.', 'بدأ المد يرتفع بالفعل.'),
    ('I can hear someone outside.', 'أسمع صوت شخص في الخارج.'),
    ('Can you see the lights?', 'هل ترين الأضواء؟'),
    ('Someone is waving at us!', 'هناك من يلوّح لنا!'),
    ('Look at the rocks!', 'انظري إلى الصخور!'),
    ('That is the signal!', 'تلك هي الإشارة!'),
    ('Where is the key?', 'أين المفتاح؟'),
    ('It was here all along.', 'كان هنا طوال الوقت.'),
]


def sample(chapters=5,pages=25):
    doc=dict(inventory=[],pages=[],translation_scope='page',require_address=True,
             cast=dict(ali=dict(address='m'),nour=dict(address='f')))
    expected={}
    for c in range(chapters):
        for j in range(pages):
            pid='c%02d-p%03d'%(c+1,j+1)
            expected[pid]={}
            rows=[]
            for i in range(len(SAMPLES)):
                src,ar=SAMPLES[(i+j)%len(SAMPLES)]
                rid='r%03d'%(i+1)
                rows.append(dict(id=rid,src=src,kind='bubble',speaker='ali',addressee='nour'))
                expected[pid][rid]=ar
            doc['inventory'].append(dict(id=pid,verified=True,regions=list(expected[pid])))
            doc['pages'].append(dict(id=pid,regions=rows,chapter=str(c+1)))
    return doc,expected


def measure(doc,expected,compact,root):
    calls=volume=items=0
    state=root/'state'
    work=copy.deepcopy(doc)
    turbo.validate(work,'next')
    pending=turbo.restore(work,state)
    while pending:
        if compact:
            request,slots=fast.make_plan(work,pending,{})
            answer=dict(batch=request['task']['batch'],ar={
                k:expected[pid][r['id']] for k,(pid,r) in slots.items()})
            checked=fast.screen(work,slots,answer['ar'])
            if checked:
                raise ValueError(checked)
            received={}
            for k,(pid,r) in slots.items():
                received.setdefault(pid,{})[r['id']]=answer['ar'][k]
        else:
            request=turbo.batch(work,pending,10)
            received={p['id']:{r['id']:expected[p['id']][r['id']] for r in p['regions']}
                      for p in request['pages']}
            answer=dict(batch=request['batch'],pages=received)
        calls+=1
        volume+=sum(len(turbo.pack(x).encode('utf-8')) for x in (request,answer))
        items+=sum(map(len,received.values()))
        for p in work['pages']:
            if p['id'] in received:
                for r in p['regions']:
                    if r['id'] in received[p['id']]:
                        r['ar']=received[p['id']][r['id']]
        pending=turbo.restore(work,state)
    if {p['id']:{r['id']:r['ar'] for r in p['regions']} for p in work['pages']}!=expected:
        raise ValueError('Text mismatch')
    return dict(batches=calls,items=items,request_and_reply_bytes=volume)


def benchmark():
    doc,expected=sample()
    with tempfile.TemporaryDirectory() as folder:
        base=measure(doc,expected,False,Path(folder))
        fast_run=measure(doc,expected,True,Path(folder))
    return dict(pages=len(expected),classic=base,fast=fast_run,
                scope='Synthetic replay. No model calls or provider latency estimates.')


if __name__=='__main__':
    print(json.dumps(benchmark(),indent=2))
