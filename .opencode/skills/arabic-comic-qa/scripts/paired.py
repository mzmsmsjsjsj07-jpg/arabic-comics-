"""Compare source and localized CBZ/ZIP by relative page stem, or two individual images."""
from pathlib import Path,PurePosixPath
from contextlib import contextmanager,ExitStack
import argparse, json, re, sys, zipfile
from PIL import Image
import balloons
from scan_book import EXT

def natural(name):
    return tuple((0,int(s),len(s)) if s.isdecimal() else (1,s.casefold())
                 for s in re.split(r'(\d+)',name))

def entries(z):
    pages={}
    total=0
    for entry in z.infolist():
        path=PurePosixPath(entry.filename.replace('\\','/'))
        if path.is_absolute() or '..' in path.parts or ':' in str(path):
            raise ValueError('Unsafe archive name')
        if entry.is_dir() or path.suffix.lower() not in EXT or any(
                p.startswith('.') or p=='__MACOSX' for p in path.parts):
            continue
        key=str(path.with_suffix('')).casefold()
        if key in pages:
            raise ValueError('Duplicate page stem '+key)
        total+=entry.file_size
        if entry.flag_bits&1 or entry.file_size>160*1024**2 or total>8*1024**3 or len(pages)>=10000:
            raise ValueError('Encrypted or oversized book')
        pages[key]=entry
    if not pages:
        raise ValueError('No reader images')
    return pages

def gray(file,mode='L'):
    with Image.open(file) as im:
        if im.width*im.height>65000000 or getattr(im,'n_frames',1)!=1:
            raise ValueError('Expected one still page under 65 MP')
        return im.convert(mode)

def paired_patches(old,new):
    import numpy as np
    from occlusion import suspects
    if old.size!=new.size:
        return []
    found=[]
    # A suspect region that was already blank in the original is not new damage.
    for item in suspects(new):
        box=item['box']
        src=np.asarray(old.crop(box).convert('L'))
        dst=np.asarray(new.crop(box).convert('L'))
        lost=int(((src<135)&(dst>=175)).sum())
        if lost>=max(15,src.size*.012):
            found.append(dict(item,source_dark_pixels_lost=lost))
    return found

def compare(source,output,sample=False,partial=True):
    report=dict(pages_scanned=0,findings=[],pre_existing=[],unchanged=[],
                scope=('New empty light shapes and possible partial covers' if partial else 'New empty light shapes')+'. Advisory only.')
    with ExitStack() as stack:
        def load(file,mode):
            if Path(file).suffix.casefold() in EXT:
                return {'single':lambda:gray(file,mode)}
            z=stack.enter_context(zipfile.ZipFile(file))
            def read(entry):
                with z.open(entry) as f:
                    return gray(f,mode)
            return {k:lambda e=e:read(e) for k,e in entries(z).items()}
        a,b=load(source,'RGB'),load(output,'RGB')
        report.update(source_pages=len(a),output_pages=len(b),sample=sample)
        for k in sorted(a.keys()|b.keys(),key=natural):
            if k not in a or k not in b:
                if k not in a or not sample:
                    report['findings'].append(dict(page=k,code='missing' if k in a else 'extra'))
                continue
            try:
                old,new=a[k](),b[k]()
                same=old.size==new.size and old.tobytes()==new.tobytes()
                if same:
                    report['unchanged'].append(k)
                hits,existing=balloons.compare_light(old.convert('L'),new.convert('L'))
                if partial and not same:
                    hits.extend(paired_patches(old,new))
                for dest,items in [('findings',hits),('pre_existing',existing)]:
                    report[dest].extend(dict(page=k,**i) for i in items)
                report['pages_scanned']+=1
            except (ValueError,OSError,zipfile.BadZipFile,Image.DecompressionBombError) as err:
                report['findings'].append(dict(page=k,code='not_checked',detail=str(err)))
    if not report['pages_scanned']:
        report['findings'].append(dict(code='no_pages_checked'))
    return report

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('original')
    p.add_argument('output')
    p.add_argument('--sample',action='store_true',help='Allow a subset of source names for trial pages only')
    p.add_argument('--empty-only',action='store_true',help='Skip the partial-cover heuristic')
    a=p.parse_args()
    try:
        report=compare(a.original,a.output,a.sample,not a.empty_only)
    except (ValueError,OSError,zipfile.BadZipFile) as exc:
        p.error(str(exc))
    print(json.dumps(report,ensure_ascii=False,indent=2))
    sys.exit(int(bool(report['findings'])))
