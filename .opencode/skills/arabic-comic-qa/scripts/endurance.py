"""Offline replay over 1,000 synthetic pages, including an interrupted SQLite transaction."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import fast
import speedcheck
import turbo


def run():
    start=time.monotonic()
    doc,answers=speedcheck.sample(10,100)
    with tempfile.TemporaryDirectory(prefix='comic-replay-') as folder:
        path=Path(folder)/'book.json'
        turbo.put(path,doc)
        state=path.parent/'.comic-turbo'/path.name
        seen=set()
        batches=0
        interrupted=None
        result=fast.step(path)
        while result['stage']=='translate':
            task=result['task']
            values={}
            keys=[]
            for frame in task['pages']:
                pid=frame['page']
                order=list(answers[pid])
                for j,line in enumerate(frame['lines']):
                    pos=frame['positions'][j]-1 if 'positions' in frame else j
                    rid=order[pos]
                    if (pid,rid) in seen:
                        raise RuntimeError('Repeated saved translation')
                    keys.append((pid,rid))
                    values[line[0]]=answers[pid][rid]
            reply=dict(batch=task['batch'],ar=values)
            if interrupted is None and len(seen)>=6000:
                # Only the test subprocess exits. It owns an isolated temporary book.
                code="""import os,sys,json,fast,longbook
from pathlib import Path
orig=longbook.store
def fail_after_write(conn,rows):
    orig(conn,rows)
    os._exit(73)
longbook.store=fail_after_write
fast.step(Path('book.json').resolve(),json.loads(sys.stdin.buffer.read()))
"""
                script=Path(__file__).resolve().parent
                code="import sys\nsys.path.insert(0,"+repr(str(script))+")\n"+code
                child=subprocess.run([sys.executable,'-c',code],cwd=folder,
                                     input=turbo.pack(reply).encode('utf8'))
                if child.returncode!=73:
                    raise RuntimeError('Interruption not injected')
                restarted=subprocess.check_output([sys.executable,str(script/'fast.py'),str(path)])
                recovered=json.loads(restarted)
                if recovered['task']!=task or recovered['progress']['text_saved']!=len(seen):
                    raise RuntimeError('Recovery changed the active batch')
                interrupted=len(seen)
            result=fast.step(path,reply)
            if result['last']['flagged'] or not keys:
                raise RuntimeError('Unexpected rejected lines')
            batches+=1
            seen.update(keys)
        status=fast.step(path,status=True)
        if status['stage']!='text_done' or status['progress']['text_pages_saved']!=1000:
            raise RuntimeError('Incomplete text inventory')
        restored=turbo.read(path)
        if turbo.restore(restored,state):
            raise RuntimeError('Missing entries')
        for p in restored['pages']:
            if {r['id']:r['ar'] for r in p['regions']}!=answers[p['id']]:
                raise RuntimeError('Changed text or IDs on '+p['id'])
        if len(seen)!=12000 or not interrupted:
            raise RuntimeError('Incomplete test')
        return dict(pages=1000,chapters=10,lines=len(seen),accepted_batches=batches,
                    interrupted_after=interrupted,restored_exactly=True,seconds=round(time.monotonic()-start,2),
                    scope='Replay with prepared translations. No model, OCR or art rendering.')

if __name__=='__main__':
    print(json.dumps(run()))
