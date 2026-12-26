"""Compare two CBZ archives using preserved page paths/stems. Never extract."""
import argparse
from collections import Counter
import json
from pathlib import PurePosixPath
import sys
import zipfile
import warnings
from PIL import Image


def inspect(path, side, issues):
    order, sizes, signatures = [], {}, {}
    with zipfile.ZipFile(path) as book:
        for entry in book.infolist():
            name = PurePosixPath(entry.filename.replace('\\', '/'))
            if entry.is_dir() or any(s.startswith('.') or s == '__MACOSX' for s in name.parts):
                continue
            if name.suffix.casefold() not in ('.jpg','.jpeg','.png','.webp','.gif','.bmp','.avif','.tif','.tiff'):
                continue
            key = str(name.with_suffix('')).casefold()
            order.append(key)
            if key in sizes:
                issues.append([side, 'duplicate_page_name', key])
            if entry.file_size > 160 * 1024 * 1024:
                issues.append([side, 'oversize_unverified', key])
                continue
            try:
                with book.open(entry) as raw, Image.open(raw) as im:
                    im.load()
                    sizes[key] = im.size
                signature = (entry.CRC, entry.file_size)
                if side == 'output' and signature in signatures:
                    issues.append([side, 'possible_repeated_image', signatures[signature], key])
                signatures[signature] = key
            except (OSError, ValueError, SyntaxError, RuntimeError, zipfile.BadZipFile,
                    Image.DecompressionBombError, Image.DecompressionBombWarning) as err:
                issues.append([side, 'unreadable_image', key, str(err)])
    if not order:
        issues.append([side, 'no_recognized_images'])
    return order, sizes


def compare(original, output, natural_order=False):
    issues = []
    with warnings.catch_warnings():
        warnings.simplefilter('error', Image.DecompressionBombWarning)
        expected, before = inspect(original, 'source', issues)
        actual, after = inspect(output, 'output', issues)
    if natural_order:
        from paired import natural
        expected=sorted(expected,key=natural)
    for code, delta in [('missing',Counter(expected)-Counter(actual)),
                        ('extra',Counter(actual)-Counter(expected))]:
        for key in delta.elements():
            issues.append(['output', code, key])
    if expected != actual and Counter(expected) == Counter(actual):
        issues.append(['output', 'archive_entry_order_changed'])
    for key in before:
        if key in after and before[key] != after[key]:
            issues.append(['output','dimensions_changed',key,before[key],after[key]])
    return dict(source_pages=len(expected), output_pages=len(actual), issues=issues)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('localized')
    parser.add_argument('--natural',action='store_true',help='Expect output entries in natural source order')
    args = parser.parse_args()
    try:
        result = compare(args.source, args.localized,args.natural)
    except (OSError, ValueError, zipfile.BadZipFile) as bad:
        parser.error(str(bad))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(1 if result['issues'] else 0)
