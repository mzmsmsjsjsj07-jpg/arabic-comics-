"""Read-only art checks for unboxed comic lettering. No image writes."""
import argparse
import json
from pathlib import Path
import sys
import numpy as np
from PIL import Image

KINDS = {'art', 'unboxed', 'sfx', 'sign', 'title', 'logo', 'on_art', 'free_text'}


def is_art(anchor, region):
    return any(str(obj.get('kind', '')).casefold() in KINDS or obj.get('on_art') is True
               for obj in (anchor, region))


def box_ok(box, size):
    return (isinstance(box, (list, tuple)) and len(box) == 4
            and all(type(v) is int for v in box)
            and 0 <= box[0] < box[2] <= size[0] and 0 <= box[1] < box[3] <= size[1])


def edges(im):
    # A large local intensity change is evidence of an edge, not its identity.
    a = np.asarray(im.convert('L'), dtype=np.int16)
    out = np.zeros(a.shape, dtype=bool)
    out[:, 1:] |= np.abs(np.diff(a, axis=1)) >= 32
    out[1:, :] |= np.abs(np.diff(a, axis=0)) >= 32
    return out


def preview(image, area, reference):
    if not all(box_ok(b, image.size) for b in (area,reference)):
        raise ValueError('Invalid comparison rectangles')
    if max(area[0], reference[0]) < min(area[2],reference[2]) and max(area[1],reference[1]) < min(area[3],reference[3]):
        raise ValueError('Choose two separate patches')
    values = []
    for b in (area,reference):
        if min(b[2]-b[0], b[3]-b[1]) < 12:
            raise ValueError('Select at least 12 pixels along each axis')
        values.append(round(float(edges(image.crop(b)).mean()),6))
    finding = 'inspect_low_detail' if values[1] >= .015 and values[0] < values[1]*.30 else 'inconclusive'
    return dict(status='manual_review',finding=finding,area_edge_fraction=values[0],
                reference_edge_fraction=values[1],source_comparison=False)


def mask_issue(mask):
    count = int(mask.sum())
    if not count:
        return 'empty'
    y = np.flatnonzero(mask.any(axis=1))
    x = np.flatnonzero(mask.any(axis=0))
    footprint = (y[-1]-y[0]+1)*(x[-1]-x[0]+1)
    if footprint >= 64 and count / footprint > .88:
        return 'rectangular'
    if count > .62*mask.size:
        return 'oversized'
    return None


def inspect(original, cleaned, output, source, target, protect):
    """All inputs are matching crops. Source/target/protect are boolean arrays."""
    problems = []
    def add(code, detail=None, level='error'):
        problems.append((level,code,detail))
    for name, mask in [('source',source),('target',target)]:
        problem = mask_issue(mask)
        if problem:
            add(name+'_ink_'+problem)
    if not protect.any():
        add('no_protected_features',level='review')
    collision = (source | target) & protect
    if collision.any():
        add('ink_over_protected_art',int(collision.sum()))
    orig, clean, result = [np.asarray(im.convert('RGBA')) for im in (original,cleaned,output)]
    erased = np.any(orig != clean,axis=-1)
    drawn = np.any(clean != result,axis=-1)
    for code,changed,allowed in [('cleanup_outside_source_ink',erased,source),
                                 ('lettering_outside_target_ink',drawn,target)]:
        spill = int((changed & ~allowed).sum())
        if spill:
            add(code,spill)
    if not (erased & source).any():
        add('source_removal_unverified',level='review')
    if not (drawn & target).any():
        add('no_visible_new_ink')
    if ((erased | drawn) & protect).any():
        add('protected_art_changed',int(((erased | drawn) & protect).sum()))
    # Compare pre-lettering artwork only. Exclude a one-pixel neighborhood of
    # source strokes so that their successful removal cannot mimic line loss.
    pad = np.pad(source,1)
    h,w = source.shape
    near = np.logical_or.reduce([pad[j:j+h,i:i+w] for j in range(3) for i in range(3)])
    before = edges(original) & ~near
    lost = before & ~edges(cleaned)
    if lost.sum() >= 6 and lost.sum() >= before.sum()*.12:
        add('background_edges_lost',{'lost':int(lost.sum()),'original':int(before.sum())})
    return problems


def check_page(page, anchors, original, output, load, flag, checked):
    items = [(r,anchors.get(r['id'],{})) for r in page['regions']
             if is_art(anchors.get(r['id'],{}),r)]
    if not items:
        return
    layers = {}
    for r,anchor in items:
        key = r['id']
        box = anchor.get('box')
        zone = anchor.get('zone')
        if not box_ok(zone,original.size) or not box_ok(box,original.size) or not (
                zone[0]<=box[0]<box[2]<=zone[2] and zone[1]<=box[1]<box[3]<=zone[3]):
            flag('review','art_zone_unverified',key)
            continue
        if r.get('action','translate') != 'translate':
            if original.crop(zone).tobytes() != output.crop(zone).tobytes():
                flag('error','retained_art_changed',key)
            continue
        required = ['cleaned','source_ink','target_ink','protected']
        missing = [k for k in required if not page.get(k)]
        if missing:
            flag('review','art_layers_missing',key,missing)
            continue
        if not layers:
            for name in required:
                layer = load(name,'RGBA' if name=='cleaned' else 'L')
                if layer.size != original.size:
                    flag('error','art_layer_size',key,name)
                    return
                if name != 'cleaned' and any(layer.histogram()[1:255]):
                    flag('error','art_mask_not_binary',key,name)
                    return
                layers[name] = layer
        crops = [im.crop(zone) for im in (original,layers['cleaned'],output)]
        masks = [np.asarray(layers[name].crop(zone))>0 for name in required[1:]]
        tx,ty = np.nonzero(masks[1])[::-1]
        if tx.size and (tx.min()+zone[0]<box[0] or tx.max()+zone[0]>=box[2]
                        or ty.min()+zone[1]<box[1] or ty.max()+zone[1]>=box[3]):
            flag('error','target_ink_out_of_bounds',key)
        for level,code,detail in inspect(*crops,*masks):
            flag(level,code,key,detail)
        checked.append('art_layers/'+key)


def main():
    parser = argparse.ArgumentParser(description='Compare two screenshot patches, advisory only.')
    parser.add_argument('image', type=Path)
    parser.add_argument('--area', nargs=4,type=int,required=True)
    parser.add_argument('--reference',nargs=4,type=int,required=True)
    args = parser.parse_args()
    try:
        with Image.open(args.image) as im:
            print(json.dumps(preview(im,args.area,args.reference),indent=2))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 1  # A single image never proves fidelity to a missing original.


if __name__ == '__main__':
    sys.exit(main())
