"""Measure one RTL balloon in a safe inner rectangle. No image writes."""
import argparse
from functools import lru_cache
import json
from pathlib import Path
import sys
from PIL import ImageFont, features


def fit(text, font_file, width, height, minimum, maximum, pad=0, gap=3, stroke=0):
    if not features.check('raqm'):
        raise ValueError('RAQM unavailable. Use the project RTL renderer for measurement.')
    w, h = width - 2*pad, height - 2*pad
    if min(w, h, minimum) <= 0 or maximum < minimum or min(pad, gap, stroke) < 0:
        raise ValueError('Invalid inner dimensions, font range, gap or stroke')
    if not text.strip() or '\n' in text.strip() or '\r' in text.strip():
        raise ValueError('Supply one nonempty paragraph per balloon')
    # Preserve explicit nonbreaking spaces in names and short units.
    tokens = [part for part in text.strip().replace('\t', ' ').split(' ') if part]
    if len(tokens) > 120 or len(text) > 1600:
        raise ValueError('Measure one short balloon at a time')
    n = len(tokens)
    for size in range(maximum, minimum-1, -1):
        font = ImageFont.truetype(str(font_file), size, layout_engine=ImageFont.Layout.RAQM)
        @lru_cache(None)
        def measure(i, j):
            line = ' '.join(tokens[i:j])
            box = font.getbbox(line, direction='rtl', language='ar',
                               anchor='ls', stroke_width=stroke)
            return line, box
        # Keep the lowest raggedness score for each suffix, minimizing line count first.
        best = {n: (0, 0, [])}
        for i in reversed(range(n)):
            for j in range(i+1, n+1):
                line, box = measure(i, j)
                length = box[2] - box[0]
                if length > w:
                    break
                if j not in best:
                    continue
                rows, score, tail = best[j]
                cost = ((w-length)/w)**2
                if j == n and i and j-i == 1 and length < .35*w:
                    cost += .8
                if j < n and tokens[j-1] in ('في', 'على', 'عن', 'من', 'إلى', 'هل', 'لن', 'لم', 'يا', 'لا'):
                    cost += .5
                candidate = (1 + rows, score+cost, [(line, box)] + tail)
                if i not in best or candidate[:2] < best[i][:2]:
                    best[i] = candidate
        if 0 not in best:
            continue
        count, _, rows = best[0]
        top = min(b[1] for _, b in rows)
        bottom = max(b[3] for _, b in rows)
        advance = bottom-top+gap
        total = advance*count-gap
        if total > h:
            continue
        baseline = (height-total)//2 - top
        lines, boxes, origins = [], [], []
        for line, (l,t,r,b) in rows:
            x = (width-(r-l))//2-l
            lines.append(line)
            boxes.append([x+l,baseline+t,x+r,baseline+b])
            origins.append([x,baseline])
            baseline += advance
        return dict(fits=True, font_px=size, lines=lines, boxes=boxes,
                    origins=origins, anchor='ls', direction='rtl', language='ar',
                    stroke_width=stroke)
    return dict(fits=False, reason='No measured fit. Rephrase or flag for review.', min_px=minimum)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('request', type=Path)
    args = parser.parse_args()
    try:
        options = json.loads(args.request.read_text(encoding='utf-8-sig'))
        options['font_file'] = args.request.resolve().parent / options['font_file']
        result = fit(**options)
    except (TypeError, ValueError, KeyError, OSError, AttributeError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result['fits'] else 1


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
