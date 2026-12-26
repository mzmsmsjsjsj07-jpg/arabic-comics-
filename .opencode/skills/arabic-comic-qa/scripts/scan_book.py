"""Read-only final-file scan for possible empty balloons. No manifest required."""
import argparse
import json
from pathlib import Path,PurePosixPath
import sys
import warnings
import zipfile
from PIL import Image
from balloons import discover

EXT={'.png','.jpg','.jpeg','.bmp','.gif','.webp','.tif','.tiff','.avif'}


def scan(path,partial=True):
    findings=[]
    checked=[]
    def inspect(name,opener):
        try:
            with opener() as raw, Image.open(raw) as im:
                if im.width*im.height>65000000:
                    raise ValueError('Too large to scan automatically')
                hits=discover(im.convert('L'))
                if partial:
                    from occlusion import suspects
                    hits.extend(suspects(im))
                checked.append(name)
                for hit in hits:
                    findings.append(dict(page=name,**hit))
        except (OSError,ValueError,RuntimeError,SyntaxError,zipfile.BadZipFile,
                Image.DecompressionBombError,Image.DecompressionBombWarning) as exc:
            findings.append(dict(page=name,code='not_checked',detail=str(exc)))
    with warnings.catch_warnings():
        warnings.simplefilter('error',Image.DecompressionBombWarning)
        if path.is_dir():
            for file in sorted(path.rglob('*')):
                if file.suffix.lower() in EXT and file.is_file() and not file.is_symlink():
                    inspect(str(file.relative_to(path)),lambda:file.open('rb'))
        elif path.suffix.lower() in ('.cbz','.zip'):
            with zipfile.ZipFile(path) as book:
                seen=set()
                for info in book.infolist():
                    name=PurePosixPath(info.filename.replace('\\','/'))
                    if info.is_dir() or name.suffix.lower() not in EXT or any(
                            part.startswith('.') or part=='__MACOSX' for part in name.parts):
                        continue
                    if str(name).casefold() in seen:
                        findings.append(dict(page=str(name),code='duplicate_name'))
                    seen.add(str(name).casefold())
                    if info.file_size>160*1024*1024:
                        findings.append(dict(page=str(name),code='oversize_not_checked'))
                        continue
                    inspect(str(name),lambda:book.open(info))
        else:
            inspect(path.name,lambda:path.open('rb'))
    if not checked:
        findings.append(dict(code='no_pages_checked'))
    return dict(pages_scanned=len(checked),pages_with_findings=len({f['page'] for f in findings if 'page' in f}),
                findings=findings,scope=('Light shapes and possible truncated lines' if partial else 'Empty light shapes')+'. Advisory only. Check against the original.')


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input',type=Path)
    parser.add_argument('--empty-only',action='store_true',help='Skip the partial-cover heuristic')
    args=parser.parse_args()
    try:
        out=scan(args.input,not args.empty_only)
    except (OSError,ImportError,ValueError,zipfile.BadZipFile) as err:
        parser.error(str(err))
    print(json.dumps(out,ensure_ascii=False,indent=2))
    sys.exit(int(bool(out['findings'])))
