"""Transactional text journal and rebuildable page queue for large manifests."""
import json
import sqlite3
import uuid
from contextlib import contextmanager,closing
import adaptive
import turbo

THRESHOLD=100
DB='longbook.sqlite3'

@contextmanager
def transaction(state):
    try:
        with closing(sqlite3.connect(state/DB,timeout=10)) as conn:
            conn.execute('PRAGMA synchronous=FULL')
            with conn:
                conn.execute('BEGIN IMMEDIATE')
                conn.execute('CREATE TABLE IF NOT EXISTS saved (k TEXT PRIMARY KEY, ar TEXT NOT NULL)')
                conn.execute('CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT NOT NULL)')
                conn.execute('''CREATE TABLE IF NOT EXISTS queue (
                    pos INTEGER PRIMARY KEY,pid TEXT UNIQUE,unmapped INTEGER,items INTEGER,
                    remaining INTEGER,ready INTEGER,held INTEGER,done INTEGER,notes TEXT,data TEXT)''')
                yield conn
    except sqlite3.Error as e:
        raise ValueError('Long-book journal unavailable. Preserve the project and check disk space: '+str(e)) from e

def get(conn,key,default=None):
    row=conn.execute('SELECT v FROM meta WHERE k=?',(key,)).fetchone()
    return json.loads(row[0]) if row else default

def setval(conn,key,value):
    conn.execute('INSERT OR REPLACE INTO meta VALUES (?,?)',(key,turbo.pack(value)))

def read_saved(state):
    if not (state/DB).exists():
        return {}
    try:
        with closing(sqlite3.connect(state/DB)) as db:
            # An interrupted first transaction can leave an empty SQLite file.
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='saved'").fetchone():
                return {}
            return dict(db.execute('SELECT k,ar FROM saved'))
    except sqlite3.Error as exc:
        raise ValueError('Check translation journal: '+str(exc)) from exc

def store(conn,writes):
    conn.executemany('INSERT OR REPLACE INTO saved VALUES(?,?)',
                     [(item['key'],item['ar']) for _,item in writes])

def save_external(state,writes):
    with transaction(state) as conn:
        store(conn,writes)
        setval(conn,'stamp',None)

def entry(pos,row,page,pending,failures):
    import fast
    pid=page['id']
    unverified=int(row.get('verified') is False)
    items=ready=0
    notes={}
    if not unverified:
        for r in page['regions']:
            if r.get('action','translate')=='translate':
                items+=1
            elif r.get('action')=='review':
                notes[r['id']]=['review_source']
    left=pending['regions'] if pending else []
    for item in left:
        issue=failures.get(item['key'],{})
        if not item['src']:
            notes[item['id']]=['missing_source']
        elif issue.get('tries',0)>=fast.MAX_TRIES:
            notes[item['id']]=issue['codes']
        else:
            ready+=1
    done=int(items>0 and not notes and not left)
    return (pos,pid,unverified,items,len(left),ready,len(notes),done,turbo.pack(notes),
            turbo.pack([row,page,pending]))

def index(conn,doc,state,failures,retry):
    turbo.validate(doc,'next')
    pending=turbo.restore(doc,state,dict(conn.execute('SELECT k,ar FROM saved')))
    if retry:
        from fast import MAX_TRIES
        for p in pending:
            for r in p['regions']:
                key=r['key']
                if failures.get(key,{}).get('tries',0)>=MAX_TRIES:
                    failures[key]=dict(failures[key],tries=0,revision=uuid.uuid4().hex[:12])
    pending={p['id']:p for p in pending}
    conn.execute('DELETE FROM queue')
    conn.executemany('INSERT INTO queue VALUES(?,?,?,?,?,?,?,?,?,?)',
        (entry(i,row,p,pending.get(p['id']),failures)
         for i,(row,p) in enumerate(zip(doc['inventory'],doc['pages']))))
    if doc.get('story'):
        doc['_story_order']={p['id']:i for i,p in enumerate(doc['pages'])}
    setval(conn,'settings',{k:v for k,v in doc.items() if k not in ('inventory','pages')})

def window(conn,mode,failures):
    import fast
    doc=get(conn,'settings')
    first=conn.execute('SELECT min(pos) FROM queue WHERE ready>0').fetchone()[0]
    doc.update(inventory=[],pages=[])
    positions={}
    pending=[]
    if first is not None:
        doc['_offset']=max(0,first-1)
        limit=doc.get('fast_pages',16) if mode['mode'] in ('ultra','ultra-turbo') else fast.sizes(doc)[0]
        # Include the preceding and following pages for dialogue continuity.
        for pos,data in conn.execute('SELECT pos,data FROM queue WHERE pos BETWEEN ? AND ? ORDER BY pos',
                                     (first-1,first+limit)):
            row,p,q=json.loads(data)
            positions[p['id']]=pos
            doc['inventory'].append(row)
            doc['pages'].append(p)
            if q:
                pending.append(q)
        result,slots=adaptive.plan(doc,pending,failures,mode)
        if not slots:
            raise ValueError('Rebuild the queue with --reindex')
    else:
        result,slots={},{}
    return doc,pending,positions,result,slots

def summary(conn,result):
    pages,waiting,total,left,todo,held,done=conn.execute('''SELECT count(*),sum(unmapped),sum(items),
        sum(remaining),sum(remaining>0),sum(held),sum(done) FROM queue''').fetchone()
    progress=dict(total_pages=pages,text_pages_saved=done,text_saved=total-left,text_mapped=total,
                  pending_text=left,pending_pages=todo,inventory_left=waiting,held=held)
    if waiting:
        progress['next_inventory']=conn.execute('SELECT pid FROM queue WHERE unmapped=1 ORDER BY pos LIMIT 1').fetchone()[0]
    if 'task' in result:
        progress['current_pages']=[p['page'] for p in result['task']['pages']]
    else:
        result['stage']='review' if held or waiting else 'text_done'
    result['progress']=progress
    if held:
        result['held']=dict((pid,json.loads(raw)) for pid,raw in
            conn.execute('SELECT pid,notes FROM queue WHERE held>0 ORDER BY pos LIMIT 5'))
    return result

def process(path,state,reply,retry,status,profile,smaller,reindex):
    import fast
    source=path.parent/'source-index.json'
    def identity():
        source_id=turbo.filekey(source) if path.name=='book.json' and source.is_file() else None
        return turbo.token(['long-v1',turbo.filekey(path),source_id])
    stamp=identity()
    with transaction(state) as conn:
        failures=get(conn,'failures')
        if failures is None:
            old=state/'fast-repair.json'
            failures=turbo.read(old) if old.is_file() else {}
        if retry or reindex or get(conn,'stamp')!=stamp:
            # Re-read after fingerprinting, never attach a prior snapshot to a new stamp.
            doc=turbo.read(path)
            if path.name=='book.json' and source.is_file():
                from book import index as source_index
                if source_index(doc)!=turbo.read(source):
                    raise ValueError('Book structure changed. Restore the matching source-index.json and book.json.')
            index(conn,doc,state,failures,retry)
            setval(conn,'stamp',stamp)
        mode=adaptive.load(state,profile,smaller,prior=get(conn,'mode'),persist=False)
        doc,pending,positions,result,slots=window(conn,mode,failures)
        if reply is not None:
            saved,failures,accepted=fast.accept(doc,state,result,slots,reply,failures,
                                                 sink=lambda writes:store(conn,writes))
            touched={pid for pid,_ in slots.values()}
            pending={q['id']:q for q in pending}
            for row,p in zip(doc['inventory'],doc['pages']):
                pid=p['id']
                if pid not in touched:
                    continue
                done=accepted.get(pid,{})
                for r in p['regions']:
                    if r['id'] in done:
                        r['ar']=done[r['id']].strip()
                q=pending[pid]
                q['regions']=[r for r in q['regions'] if r['id'] not in done]
                conn.execute('INSERT OR REPLACE INTO queue VALUES(?,?,?,?,?,?,?,?,?,?)',
                             entry(positions[pid],row,p,q if q['regions'] else None,failures))
            adaptive.update(state,mode,saved,persist=False)
            result=window(conn,mode,failures)[3]
            result['last']=saved
        setval(conn,'mode',mode)
        setval(conn,'failures',failures)
        if identity()!=stamp:
            raise ValueError('Manifest changed during scheduling. Request the current task again.')
        summary(conn,result)
        if status and 'task' in result:
            task=result.pop('task')
            result.update(chapter=task['chapter'],next_pages=result['progress']['current_pages'])
        if status:
            report=dict(result)
            report['held']={pid:json.loads(raw) for pid,raw in conn.execute(
                'SELECT pid,notes FROM queue WHERE held>0 ORDER BY pos')}
            report['awaiting_inventory']=[r[0] for r in conn.execute(
                'SELECT pid FROM queue WHERE unmapped=1 ORDER BY pos')]
            report['pending_ids']=[r[0] for r in conn.execute(
                'SELECT pid FROM queue WHERE remaining>0 ORDER BY pos')]
    if status:
        turbo.put(state/'progress.json',report)
        result['report']=str(state/'progress.json')
    return result
