"""Local batch checks for Arabic comics. Read-only. Python 3.9+."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys
import unicodedata as ud


from functools import lru_cache

def clean(s):
    return _normalize(s) if len(s)>300 else _short(s)

def _normalize(s):
    return ''.join(c for c in ud.normalize('NFKC', s).casefold()
                   if c != 'ـ' and ud.category(c) not in ('Mn', 'Cf')).strip()


_short=lru_cache(2048)(_normalize)

def nums(s):
    return [''.join(str(ud.decimal(c)) for c in token)
            for token in re.findall(r'\d+', s)]


def arabic(s):
    return any('ARABIC' in ud.name(c, '') and c.isalpha() for c in s)


def ids(seq):
    if not isinstance(seq, list) or any(not isinstance(x, str) or not x.strip()
                                        or x.strip() != x for x in seq):
        raise ValueError('Use a list of nonempty string IDs without outer spaces')
    return seq


def rect(v):
    if not (isinstance(v, list) and len(v) == 4 and all(type(x) is int for x in v)
            and 0 <= v[0] < v[2] and 0 <= v[1] < v[3]):
        raise ValueError('Invalid rectangle, use [left, top, right, bottom]')
    return tuple(v)


def inside(a, b):
    return b[0] <= a[0] and b[1] <= a[1] and a[2] <= b[2] and a[3] <= b[3]


def overlap(a, b):
    return max(a[0], b[0]) < min(a[2], b[2]) and max(a[1], b[1]) < min(a[3], b[3])


def visual(page, folder, flag, checked, anchors):
    import balloons
    from PIL import Image, ImageChops
    def load(key, mode):
        name = page[key]
        path = (folder / name).resolve()
        if not path.is_relative_to(folder):
            raise ValueError('Keep image paths under the manifest folder')
        with Image.open(path) as im:
            return im.convert(mode)
    a, b = load('original', 'RGBA'), load('output', 'RGBA')
    if a.size != b.size:
        flag('error', 'dimensions_changed')
        return None
    checked.append('dimensions')
    artguard = None
    try:
        import artguard
        artguard.check_page(page,anchors,a,b,load,flag,checked)
    except ImportError:
        flag('review','art_guard_unavailable')
    for region in page['regions']:
        key = region['id']
        anchor = anchors.get(key,{})
        surface = str(anchor.get('kind') or region.get('kind','')).casefold()
        if surface not in ('bubble','caption','thought','balloon') and not (
                anchor.get('on_art') or region.get('on_art') or
                (artguard is not None and artguard.is_art(anchor,region))):
            flag('review','classify_text_surface',key)
    if 'letter_alpha' in page or 'proof_version' in page:
        import printcheck
        printcheck.verify(page,anchors,a,b,load,flag,checked)
    elif page.get('target_ink') and page.get('cleaned'):
        import printcheck
        printcheck.legacy_support(page,b,load,flag,checked)
    gray = b.convert('L')
    clean_layer = load('cleaned', 'L') if 'cleaned' in page else None
    if clean_layer is not None and clean_layer.size != b.size:
        flag('error', 'cleaned_dimensions_changed')
        clean_layer = None
    if page.get('scan', True):
        try:
            hits,stable=balloons.compare_light(a.convert('L'),gray)
            checked.append('pre_existing_light_shapes/'+str(len(stable)))
            for finding in hits:
                flag('review', finding['code'], detail=finding['box'])
            checked.append('empty_balloon_scan')
        except ImportError:
            flag('review','scan_unavailable_check_manually')
    else:
        flag('review','scan_skipped_check_manually')
    for r in page['regions']:
        if r.get('action','translate') != 'translate':
            continue
        key = r['id']
        anchor = anchors.get(key, {})
        area = anchor.get('box',r.get('safe'))
        if clean_layer is None:
            flag('review','clean_layer_missing',key)
        if area and inside(rect(area),(0,0,*b.size)):
            original_zone = anchor.get('source_box',area)
            if artguard and artguard.is_art(anchor,r):
                original_zone = anchor.get('zone',original_zone)
            if not inside(rect(original_zone),(0,0,*a.size)):
                flag('error','bad_source_box',key)
            elif clean_layer is not None and a.crop(original_zone).convert('L').tobytes()==clean_layer.crop(original_zone).tobytes():
                flag('review','source_removal_unverified',key)
            if a.crop(area).tobytes()==b.crop(area).tobytes():
                flag('error','unchanged_translated_region',key)
        if not area:
            flag('review','balloon_position_unverified',key)
            continue
        box = rect(area)
        if not inside(box,(0,0,*b.size)):
            flag('error','source_box_off_page',key)
            continue
        state = balloons.measure(gray,box,clean_layer)
        if state['state'] == 'blank_suspect':
            flag('error','empty_rendered_region',key,area)
        elif state['state'] != 'contrast_present':
            flag('review','large_change_in_region',key)
        checked.append('ink/'+key)
        if not anchor.get('box'):
            flag('review','source_position_unverified',key)
        for idx, line in enumerate(r.get('lines',[]) or []):
            linebox = rect(line)
            if anchor.get('box') and not inside(linebox,box):
                flag('error','line_in_wrong_balloon_or_outside_anchor',key,idx+1)
            if inside(linebox,(0,0,*b.size)):
                result = balloons.measure(gray,linebox,clean_layer)
                if result['state'] == 'blank_suspect':
                    flag('review','empty_rendered_line',key,idx+1)
        if 'drawn' not in r:
            flag('review','draw_text_unverified',key)
        elif ' '.join(r['drawn'].split()) != ' '.join(r.get('ar','').split()):
            flag('error','draw_text_mismatch',key)
    # On a lossless clean-only baseline every new stroke must be accounted for.
    if clean_layer is not None:
        delta_final = ImageChops.difference(b, load('cleaned','RGBA'))
        changed = delta_final.getchannel(0)
        for channel in range(1,4):
            changed = ImageChops.lighter(changed,delta_final.getchannel(channel))
        # Tally the numerical histogram outside reported line rectangles.
        # Union intervals on each row so overlapping boxes never double-count.
        rows = {}
        for item in page['regions']:
            if item.get('action','translate') != 'translate':
                continue
            for raw in item.get('lines',[]) or []:
                l,t,x2,y2=rect(raw)
                if inside((l,t,x2,y2),(0,0,*b.size)):
                    for y in range(t,y2):
                        rows.setdefault(y,[]).append((l,x2))
        unassigned = changed.width*changed.height-changed.histogram()[0]
        for y, spans in rows.items():
            end=0
            for l,x2 in sorted(spans):
                l=max(end,l)
                if x2>l:
                    strip=changed.crop((l,y,x2,y+1))
                    unassigned-=x2-l-strip.histogram()[0]
                    end=x2
        if unassigned:
            flag('error','unreported_ink_outside_lines',detail=unassigned)
        checked.append('final_ink_bounds')
    diff = ImageChops.difference(a, b)
    delta = diff.getchannel(0)
    for i in range(1, 4):
        delta = ImageChops.lighter(delta, diff.getchannel(i))
    if any(r.get('action', 'translate') == 'translate' for r in page['regions']) and not delta.getbbox():
        flag('review', 'unchanged_page')
    if 'mask' in page:
        mask = load('mask', 'L')
        if mask.size != a.size or any(mask.histogram()[1:255]):
            flag('error', 'invalid_edit_mask')
        elif mask.getextrema() == (255, 255):
            flag('review', 'unrestricted_edit_mask')
        else:
            outside = ImageChops.multiply(delta, ImageChops.invert(mask))
            changed = outside.width * outside.height - outside.histogram()[0]
            if changed:
                flag('review', 'pixels_outside_mask', detail=changed)
            checked.append('outside_mask')
    else:
        flag('review', 'no_edit_mask')
    # A broad edit mask must never authorize cleanup of a neighboring panel.
    from PIL import ImageDraw
    permitted = Image.new('1',a.size)
    pen = ImageDraw.Draw(permitted)
    for region in page['regions']:
        anchor=anchors.get(region['id'],{})
        if region.get('action','translate')!='translate':
            if anchor.get('box') and delta.crop(rect(anchor['box'])).getbbox():
                flag('error','kept_region_changed',region['id'])
            continue
        art_area=anchor.get('zone') if artguard and artguard.is_art(anchor,region) else None
        for zone in (anchor.get('box'),anchor.get('source_box'),art_area):
            if zone:
                l,t,u,v=rect(zone)
                pen.rectangle((l,t,u-1,v-1),fill=1)
    if ImageChops.multiply(delta,ImageChops.invert(permitted.convert('L'))).getbbox():
        flag('error','edit_outside_inventory')
    if clean_layer is not None:
        diffclean=ImageChops.difference(a,load('cleaned','RGBA'))
        for ch in diffclean.split():
            if ImageChops.multiply(ch,ImageChops.invert(permitted.convert('L'))).getbbox():
                flag('error','cleanup_outside_inventory')
                break
    return (0, 0, *a.size)


def check(doc, folder):
    issues, evidence = [], {}
    def issue(level, code, p='', r='', detail=None):
        item = dict(level=level, code=code, page=p, region=r)
        if detail is not None:
            item['detail'] = detail
        issues.append(item)

    def compare(expected, actual, kind, p=''):
        exp, got = ids(expected), ids(actual)
        e, g = set(exp), set(got)
        if len(e) != len(exp):
            raise ValueError('Duplicate ID in inventory ' + p)
        for key, count in Counter(got).items():
            if count > 1:
                issue('error', 'duplicate_' + kind, p or key, key if p else '')
            if key not in e:
                issue('error', 'unexpected_' + kind, p or key, key if p else '')
        for key in exp:
            if key not in g:
                issue('error', 'missing_' + kind, p or key, key if p else '')
        if exp != got and e == g and len(exp) == len(got):
            issue('error', kind + '_order', p)
    mode = doc.get('mode', 'text')
    if mode not in ('text', 'pages'):
        raise ValueError('mode must be text or pages')
    inventory = doc['inventory']
    if not isinstance(inventory, list) or not inventory:
        raise ValueError('Provide a nonempty independent inventory')
    pages = doc['pages']
    if not isinstance(pages, list):
        raise ValueError('pages must be a list')
    compare([row['id'] for row in inventory], [p['id'] for p in pages], 'page')
    expected = {row['id']: ids(row['regions']) for row in inventory}
    if any(len(seq) != len(set(seq)) for seq in expected.values()):
        raise ValueError('Duplicate region in inventory')
    source_rows = {row['id']:row for row in inventory}
    positions = {row['id']: row.get('anchors',{}) for row in inventory}
    for pid,anchors in positions.items():
        if not isinstance(anchors,dict) or set(anchors)-set(expected[pid]):
            raise ValueError('Unknown balloon anchor in inventory ' + pid)
        used = set()
        for anchor in anchors.values():
            box = rect(anchor['box'])
            if box in used:
                issue('error','shared_source_box',pid)
            used.add(box)
    terms = []
    for name, forms in doc.get('glossary', {}).items():
        if not clean(name) or not ids(forms) or not all(map(clean, forms)):
            raise ValueError('Each glossary key needs approved forms')
        terms.append((re.compile(r'(?<!\w)' + re.escape(clean(name)) + r'(?!\w)'), forms, name))
    for p in pages:
        pid = p['id']
        def flag(level, code, rid='', detail=None):
            issue(level, code, pid, rid, detail)
        regions = p['regions']
        if not isinstance(regions, list):
            raise ValueError('regions must be a list')
        compare(expected.get(pid, []), [r['id'] for r in regions], 'region', pid)
        checked = evidence[pid] = ['inventory', 'text_rules']
        anchors = positions.get(pid,{})
        bounds = None
        row=source_rows.get(pid,{})
        import agreement
        agreement.audit(doc,row,p,flag)
        if row.get('source_type') in ('photo','screenshot'):
            flag('review','reference_only_verify_original')
        for aid,source_anchor in anchors.items():
            if source_anchor.get('partial'):
                flag('review','source_fragment',aid)
        if 'panels' in row or doc.get('require_panels') or any('panel' in a for a in anchors.values()):
            try:
                import panels
                panels.audit(row,p,flag,before=(mode=='text' and not any('lines' in r for r in regions)))
                if row.get('panels'):
                    checked.append('panel_assignments')
            except ImportError:
                flag('review','panel_check_unavailable')
        if mode == 'pages':
            try:
                bounds = visual(p, folder, flag, checked, anchors)
            except (ImportError, OSError, ValueError, KeyError, TypeError) as err:
                flag('review', 'images_unverified', detail=str(err))
        boxes, seen = [], {}
        for r in regions:
            key = r['id']
            action = r.get('action', 'translate')
            anchor = anchors.get(key,{})
            if anchor.get('speaker') and r.get('speaker') and r['speaker'] != anchor['speaker']:
                flag('review','check_speaker_assignment',key)
            if anchor.get('required',True) and anchor and action == 'keep':
                flag('error','required_balloon_skipped',key)
            if action in ('keep', 'review'):
                if not r.get('reason', '').strip():
                    flag('error', 'reason_required', key)
                if action == 'review':
                    flag('review', 'open_region', key)
                continue
            if action != 'translate':
                raise ValueError('Unknown action for ' + key)
            src, target = r.get('src', ''), r.get('ar', '')
            s, t = clean(src), clean(target)
            if re.search(r'(?:--|—)\s*$',src) and not t.endswith(('—','--')):
                flag('review','interruption_lost',key)
            if anchor.get('style')=='cry' and '!' in src and '!' not in target:
                flag('review','cry_punctuation_lost',key)
            if not s:
                flag('review', 'source_unverified', key)
            if not t or re.fullmatch(r'[\[\]<> _-]*(todo|tbd|null|missing|ترجمة هنا)[\[\]<> _-]*', t):
                flag('error', 'empty_translation', key)
                continue
            if '\ufffd' in target or re.search(r'[\u202a-\u202e]', target):
                flag('error', 'encoding_or_bidi_override', key)
            if re.search(r'[\ufb50-\ufdff\ufe70-\ufefc]', target):
                flag('review', 'pre_shaped_text', key)
            if any(c.isalpha() for c in s) and not arabic(t):
                flag('review', 'no_arabic_letters', key)
            if re.search(r'[a-z]{2,}', t):
                flag('review', 'latin_text', key)
            if nums(s) != nums(t):
                flag('review', 'check_numbers', key)
            if re.search(r"\b(no|not|never|none|nothing|neither|without|cannot)\b|n['’]t\b", s) and not re.search(
                    r'(?<!\w)[وف]?(?:لا|لم|لن|ألم|ألن|أليس\w*|ما|ليس\w*|لست\w*|غير|دون|بدون|كلا|إيا\w*|مستحيل)\b', t):
                if not re.search(r'(?<!\w)لو\s.+?\sلما\s',t):
                    flag('review', 'check_negation', key)
            if re.search(r"\b(?:do(?:es)?(?: not|n['’]t) have to|need(?: not|n['’]t))\b", s) and re.search(
                    r'يجب ألا|يجب أن لا|ممنوع|يحظر|لا يجوز|^لا ت', t):
                flag('review', 'obligation_vs_prohibition', key)
            if re.search(r'[?,;]|\s+[،؟!…]', t):
                flag('review', 'punctuation', key)
            if re.search(r'(?<!\w)([\u0621-\u064a]{2,})\s+\1(?!\w)', t):
                flag('review', 'repeated_word', key)
            if re.search(r'(?<!\w)([\u0621-\u064a]{2,})[!؟?.…]+[\s…]*\1(?!\w)',t):
                flag('review','possible_merged_reply',key)
            for pattern, forms, name in terms:
                if pattern.search(s) and not any(clean(form) in t for form in forms):
                    flag('review', 'check_term', key, name)
            if len(t) >= 8 and t in seen and seen[t][0] != s:
                flag('review', 'same_translation', key, seen[t][1])
            seen[t] = (s, key)
            if mode == 'pages' or 'lines' in r or 'safe' in r:
                if not r.get('lines') or not r.get('safe'):
                    flag('review', 'geometry_unverified', key)
                    continue
                safe = rect(r['safe'])
                if bounds and not inside(safe, bounds):
                    flag('error', 'safe_off_page', key)
                allowed = None
                if anchor.get('shape') is not None:
                    try:
                        import layout
                        allowed = layout.interior(anchor,p.get('reserved',[]))
                        checked.append('shape/'+key)
                    except (ImportError,ValueError,TypeError) as err:
                        flag('review','shape_unverified',key,str(err))
                elif mode=='pages' and str(anchor.get('kind') or r.get('kind','')).casefold() in ('bubble','balloon','thought'):
                    flag('review','confirm_inset_shape',key)
                prev = -1
                for number, raw in enumerate(r['lines'],1):
                    line = rect(raw)
                    if allowed is not None and not layout.contains(allowed,anchor,line):
                        flag('error','line_outside_interior',key,number)
                    if any(overlap(line,rect(fixed)) for fixed in p.get('reserved',[])):
                        flag('error','line_over_protected_area',key,number)
                    if line[1] < prev:
                        flag('review', 'line_order', key)
                    prev = line[1]
                    if not inside(line, safe):
                        flag('error', 'outside_safe_box', key)
                    for other, box in boxes:
                        if overlap(line, box):
                            flag('error', 'line_boxes_overlap', key, other)
                    boxes.append((key, line))
                checked.append('boxes/' + key)
    return dict(expected_pages=len(inventory), supplied_pages=len(pages),
                expected_regions=sum(map(len, expected.values())),
                checked=evidence, errors=sum(i['level'] == 'error' for i in issues),
                review=sum(i['level'] == 'review' for i in issues), issues=issues,
                manual_checks=['source coverage', 'meaning and voice', 'visual result if applicable'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    args = parser.parse_args()
    try:
        result = check(json.loads(args.manifest.read_text(encoding='utf-8-sig')),
                       args.manifest.resolve().parent)
    except (ValueError, OSError, TypeError, KeyError, AttributeError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result['issues'] else 0


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main())
