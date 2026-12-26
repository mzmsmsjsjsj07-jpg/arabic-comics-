"""Read-only lettering checks. Pillow for boxes, NumPy and SciPy for discovery."""
import argparse
import json
import sys
from pathlib import Path
from PIL import Image, ImageChops


def measure(gray, box, cleaned=None):
    """Count credible contrasts inside an inset, border-free text area."""
    x,y,r,b = box
    if not (0 <= x < r <= gray.width and 0 <= y < b <= gray.height):
        raise ValueError('Box outside page')
    area = (r-x)*(b-y)
    inner = gray.crop(box)
    if cleaned is not None:
        if gray.size != cleaned.size:
            raise ValueError('Cleaned page size differs')
        hist = ImageChops.difference(inner, cleaned.crop(box)).histogram()
        ink = sum(hist[32:])
        method = 'difference_from_clean'
    else:
        hist = inner.histogram()
        total = 0
        for bg, count in enumerate(hist):
            total += count
            if total * 2 >= area:
                break
        ink = sum(count for k,count in enumerate(hist) if abs(k-bg) >= 48)
        method = 'contrast'
    minimum = max(3, min(40, round(area * .0008)))
    state = 'blank_suspect' if ink < minimum else 'contrast_present'
    if method == 'difference_from_clean' and ink > area*.60:
        state = 'excessive_change'
    return dict(state=state, method=method, pixels=ink, box=list(box))


def discover(gray):
    """Suggest large, light, nearly empty shapes independently of OCR IDs."""
    import numpy as np
    from scipy import ndimage as ndi
    import math
    scale = min(1.0, 2000 / max(gray.size))
    if scale < 1:
        image = gray.resize((round(gray.width*scale),round(gray.height*scale)), Image.Resampling.LANCZOS)
    else:
        image = gray
    a = np.asarray(image)
    h,w = a.shape
    labels, n = ndi.label(a >= 210)
    sizes = np.bincount(labels.ravel())
    minimum = max(80, int(h*w*.00022))
    candidates = []
    for i, sl in enumerate(ndi.find_objects(labels), 1):
        if sizes[i] < minimum:
            continue
        ys, xs = sl
        bh,bw = ys.stop-ys.start,xs.stop-xs.start
        if min(bh,bw)<10 or bw < .05*w or not .7 <= bw/bh <= 4.0 or bw*bh > .50*h*w:
            continue
        if xs.start == 0 or ys.start == 0 or xs.stop == w or ys.stop == h:
            continue
        part = labels[sl] == i
        if part.mean() < .54:
            continue
        # A border or tail can skew the bounding box. Use the largest clear disk.
        dist = ndi.distance_transform_edt(np.pad(part,1))[1:-1,1:-1]
        cy,cx = np.unravel_index(dist.argmax(), dist.shape)
        radius = float(dist[cy,cx])
        if radius < max(5., .28 * min(bh,bw)):
            continue
        # Reject extensive enclosed dark letters, even if the center is quite empty.
        holes = ndi.binary_fill_holes(part) & ~part
        if holes.sum() > max(4, .003 * sizes[i]):
            continue
        bounds = [int(xs.start/scale),int(ys.start/scale),
                  min(gray.width,math.ceil(xs.stop/scale)),min(gray.height,math.ceil(ys.stop/scale))]
        center = [int((xs.start+cx)/scale),int((ys.start+cy)/scale)]
        candidates.append(dict(code='inspect_possible_empty_balloon',box=bounds,center=center))
    return candidates


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('--boxes',type=Path,help='UTF-8 JSON object mapping IDs to inset rectangles')
    parser.add_argument('--cleaned',type=Path,help='Matched clean-only image for box checks')
    parser.add_argument('--scan',action='store_true',help='Also discover possible empty light bubbles')
    args = parser.parse_args()
    report = {}
    try:
        with Image.open(args.image) as im:
            gray = im.convert('L')
        clean = None
        if args.cleaned:
            if not args.boxes:
                raise ValueError('--cleaned requires --boxes')
            with Image.open(args.cleaned) as im:
                clean = im.convert('L')
        if args.boxes:
            boxes = json.loads(args.boxes.read_text(encoding='utf-8-sig'))
            if not isinstance(boxes,dict) or not boxes:
                raise ValueError('Provide at least one ID and rectangle')
            report['regions'] = {k:measure(gray,b,clean) for k,b in boxes.items()}
        if args.scan or not args.boxes:
            report['candidates'] = discover(gray)
    except (ImportError, OSError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return int(bool(report.get('candidates')) or any(
        v['state'] != 'contrast_present' for v in report.get('regions',{}).values()))


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())

def compare_light(original, result):
    """Suppress only candidates whose interior was already light in the source.
    For scan-only use. Region checks must still run even if this returns no hits.
    """
    import numpy as np
    from scipy import ndimage as ndi
    if original.size != result.size:
        raise ValueError('dimensions_changed')
    hits, stable = [], []
    for hit in discover(result):
        b = hit['box']
        new = np.asarray(result.crop(b))
        old = np.asarray(original.crop(b))
        if np.array_equal(new, old):
            stable.append(hit)
            continue
        # Inspect the connected interior, not the rectangular corners (art).
        cx,cy = hit['center']
        labels,_ = ndi.label(new >= 205)
        label = labels[cy-b[1],cx-b[0]]
        if not label:
            hits.append(hit)
            continue
        core = ndi.binary_erosion(labels==label,iterations=max(1,round(min(new.shape)*.026)))
        if not core.any():
            hits.append(hit)
            continue
        removed = int(((old < 170) & core).sum())
        displacement = np.abs(old.astype('i2')-new)[core]
        if removed >= max(2,round(core.sum()*.0006)):
            hits.append(dict(hit,code='inspect_new_empty_balloon',lost_dark_pixels=removed))
        elif (displacement>36).mean()>.012:
            hits.append(hit)
        else:
            stable.append(hit)
    return hits,stable
