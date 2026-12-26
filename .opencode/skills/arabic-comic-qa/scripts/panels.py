"""Bind approved translations to immutable source panels and regions before drawing."""
import argparse
import json
from pathlib import Path
import sys
from collections import Counter
import layout


def source_warnings(row):
    issues=[]
    if row.get('source_type') in ('screenshot','photo'):
        issues.append(dict(level='review',code='reference_only_verify_original',region=''))
    for key,anchor in row.get('anchors',{}).items():
        if anchor.get('partial'):
            issues.append(dict(level='review',code='source_fragment',region=key))
    return issues


def group_check(row, blocks, flag):
    groups={}
    for key in row['regions']:
        a=row['anchors'].get(key,{})
        if a.get('group'):
            groups.setdefault(a['group'],[]).append(key)
    for keys in groups.values():
        previous=None
        voice_size=0
        for key in keys:
            a=row['anchors'][key]
            b=blocks.get(key,{})
            if not b.get('boxes'):
                flag('review','missing_group_run',key)
                continue
            if a.get('panel')!=row['anchors'][keys[0]].get('panel'):
                flag('error','group_crosses_panels',key)
            first=min(box[1] for box in b['boxes'])
            if previous is not None and first<previous:
                flag('error','group_reading_order',key)
            previous=max(box[3] for box in b['boxes'])
            size=b.get('font_px',0)
            if not size:
                flag('review','run_size_unverified',key)
            if a.get('style')=='speech':
                voice_size=size
            if a.get('style')=='cry' and voice_size and size<=voice_size:
                flag('review','cry_emphasis_lost',key)


def audit(row, page, flag, before=False):
    """Validate the frozen source inventory against the independent draw log."""
    panels=row.get('panels',{})
    anchors=row.get('anchors',{})
    if not isinstance(panels,dict) or not panels:
        flag('review','panel_map_missing')
        return
    if not before:
        group_check(row, {r['id']:dict(boxes=r.get('lines'),font_px=r.get('font_px',0)) for r in page['regions']},flag)
    allowed={}
    for panel,spec in panels.items():
        if not isinstance(panel,str) or not panel.strip():
            raise ValueError('A panel needs a nonempty string ID')
        allowed[panel]=layout.interior(spec)
    for key in row['regions']:
        anchor=anchors.get(key,{})
        if anchor.get('panel') not in panels or not anchor.get('kind'):
            flag('review','source_location_missing',key)
    for r in page['regions']:
        key=r['id']
        anchor=anchors.get(key,{})
        panel=anchor.get('panel')
        if panel not in panels:
            continue
        kind=anchor.get('kind')
        if r.get('action','translate')=='review':
            flag('review','unresolved_source',key)
            continue
        if r.get('action','translate')=='keep':
            if anchor.get('required',True) or not r.get('reason','').strip():
                flag('error','unjustified_keep',key)
            continue
        if r.get('action','translate')!='translate':
            flag('error','unknown_action',key)
        if not r.get('ar','').strip():
            flag('error','missing_arabic',key)
        # Never silently accept a renderer's inferred destination.
        for field,expected,code in [('panel',panel,'panel_mismatch'),('kind',kind,'surface_mismatch'),
                                    ('target_id',key,'wrong_destination')]:
            if field in r and r[field]!=expected:
                flag('error',code,key,dict(expected=expected,actual=r[field]))
            elif field not in r and not before:
                flag('review','missing_draw_'+field,key)
        if kind=='sfx' and not anchor.get('translate_sfx',False):
            flag('review','verify_effect_translation',key)
        for n,line in enumerate(r.get('lines',[]),1):
            if not layout.contains(allowed[panel],panels[panel],line):
                flag('error','line_outside_source_panel',key,n)
            if anchor.get('shape') and not layout.contains(layout.interior(anchor),anchor,line):
                flag('error','line_outside_source_region',key,n)


def prepare(doc,folder,proof=False,frozen=None):
    """Plan one page. No partial plan is released when a required item fails."""
    row,page=doc['inventory'][0],doc['pages'][0]
    if len(doc['inventory'])!=1 or len(doc['pages'])!=1 or row['id']!=page['id']:
        raise ValueError('Use one matching page per planning request')
    issues=[]
    def flag(level,code,key='',detail=None):
        issues.append(dict(level=level,code=code,region=key,detail=detail))
    warnings=source_warnings(row)
    if not proof:
        issues.extend(warnings)
    expected=row['regions']
    actual=[r['id'] for r in page['regions']]
    if len(set(expected))!=len(expected) or Counter(expected)!=Counter(actual):
        flag('error','inventory_mismatch')
    audit(row,page,flag,before=True)
    import agreement
    agreement.audit(doc,row,page,flag)
    if issues:
        return dict(ready=False,issues=issues,planned=[])
    translations={r['id']:r for r in page['regions']}
    reserved=list(page.get('reserved',[]))
    items=[]
    for key in expected:
        a=row['anchors'][key]
        r=translations[key]
        if r.get('action')=='keep':
            reserved.append(a['box'])
            continue
        if not a.get('shape') or 'box' not in a:
            flag('review','source_shape_required',key)
            continue
        # Only source geometry and approved typography are allowed into layout.
        item={k:a[k] for k in ('box','shape','exclude','pad','minimum','maximum','gap','stroke','font_file') if k in a}
        if frozen and key in frozen:
            reserved.extend(frozen[key]['boxes'])
            items.append(dict(item,id=key,text=r['ar'],_reuse=frozen[key]))
        else:
            items.append(dict(item,id=key,text=r['ar']))
    planned=[]
    if items and not issues:
        request=dict(items=[item for item in items if '_reuse' not in item],reserved=reserved,font_file=doc.get('font_file'))
        proposal=layout.plan(request,folder)
        issues.extend(proposal['issues'])
        ready={b['id']:b for b in proposal['planned']}
        for item in items:
            block=item.get('_reuse') or ready.get(item['id'])
            if not block:
                continue
            key=block['id']
            a=row['anchors'][key]
            spec=row['panels'][a['panel']]
            allowed=layout.interior(spec)
            if any(not layout.contains(allowed,spec,line) for line in block['boxes']):
                flag('error','proposed_text_outside_panel',key)
            planned.append(dict(block,panel=a['panel'],kind=a['kind'],target_id=key,
                                font_file=a.get('font_file') or doc.get('font_file')))
    if not issues:
        group_check(row,{b['id']:b for b in planned},flag)
    return dict(page=row['id'],ready=not issues and not proof,proof_only=proof,
                warnings=warnings,issues=issues,planned=[] if issues else planned)


if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('request',type=Path)
    parser.add_argument('--proof',action='store_true',help='Measure visible fragments only. Never ready for final output.')
    args=parser.parse_args()
    path=args.request
    try:
        result=prepare(json.loads(path.read_text(encoding='utf-8-sig')),path.resolve().parent,args.proof)
    except (OSError,TypeError,ValueError,KeyError,IndexError,AttributeError) as exc:
        parser.error(str(exc))
    print(json.dumps(result,ensure_ascii=False,indent=2))
    sys.exit(int(not result['ready']))
