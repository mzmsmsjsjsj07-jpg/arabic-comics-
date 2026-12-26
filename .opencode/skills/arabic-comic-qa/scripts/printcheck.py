"""Compare the decoded proof with the original transparency of the shaped lettering."""
import re
import numpy as np
from PIL import Image
import artguard
import layout

def combine(clean,alpha,page,anchors):
    if alpha.shape!=(clean.height,clean.width) or alpha.dtype!=np.uint8:
        raise ValueError('Incorrect glyph alpha format')
    light_ink=None
    colors={}
    for reg in page['regions']:
        if reg.get('action','translate')!='translate':
            continue
        key=reg['id']
        a=anchors[key]
        choice=a.get('ink_color','black')
        rgb=isinstance(choice,str) and re.fullmatch('#[0-9a-fA-F]{6}',choice)
        if (not rgb and choice not in ('auto','black','white')) or (choice!='black' and not artguard.is_art(a,reg)):
            raise ValueError('Use black inside light surfaces and black, white auto, source or #RRGGBB for art '+key)
        if choice!='black':
            l,t,r,b=layout.rect(a['box'])
            own=layout.interior(a,page.get('reserved',[])) & (alpha[t:b,l:r]>0)
            if choice=='auto':
                lum=np.asarray(clean.crop((l,t,r,b)).convert('L'))[own & (alpha[t:b,l:r]>=160)]
                if not lum.size:
                    raise ValueError('Missing solid ink '+key)
                # Maximize worst-case local contrast across the actual thick strokes.
                choice='white' if 255-np.percentile(lum,95)>np.percentile(lum,5) else 'black'
            if choice=='white' or rgb:
                if light_ink is None:
                    light_ink=np.zeros((*alpha.shape,3),np.uint8)
                light_ink[t:b,l:r][own]=list(bytes.fromhex(choice[1:])) if rgb else 255
        colors[key]=choice
    fg=Image.new('RGB',clean.size,'black') if light_ink is None else Image.fromarray(light_ink).convert('RGB')
    return Image.composite(fg,clean,Image.fromarray(alpha)),colors

def verify(page,anchors,original,output,load,flag,checked):
    if not page.get('letter_alpha'):
        if page.get('proof_version'):
            flag('error','missing_letter_alpha')
        return
    needed=('cleaned','target_ink','source_ink','mask','protected')
    if any(not page.get(name) for name in needed):
        flag('error','missing_print_evidence')
        return
    clean=load('cleaned','RGB')
    alpha=load('letter_alpha','L')
    if clean.size!=output.size or alpha.size!=output.size:
        flag('error','print_layer_dimensions')
        return
    alpha=np.asarray(alpha)
    target=alpha>0
    masks={}
    for name in needed[1:]:
        layer=load(name,'L')
        if layer.size!=output.size or any(layer.histogram()[1:255]):
            flag('error','invalid_print_mask',detail=name)
            return
        masks[name]=np.asarray(layer)>0
    src=masks['source_ink']
    if not np.array_equal(masks['target_ink'],target):
        flag('error','alpha_mask_mismatch')
    if not np.array_equal(masks['mask'],src|target) or ((src|target)&masks['protected']).any():
        flag('error','inconsistent_protection')
    erased=np.any(np.asarray(clean)!=np.asarray(original.convert('RGB')),axis=2)
    if (erased & ~src).any():
        flag('error','unreported_cleanup_pixels',detail=int((erased & ~src).sum()))
    expected,colors=combine(clean,alpha,page,anchors)
    if page.get('print_colors')!=colors:
        flag('error','print_colors_mismatch')
    mismatch=np.any(np.asarray(expected)!=np.asarray(output.convert('RGB')),axis=2)
    if output.convert('RGBA').getchannel('A').getextrema()!=(255,255):
        flag('error','unexpected_transparency')
    if mismatch.any():
        flag('error','saved_print_mismatch',detail=int(mismatch.sum()))
    # The mask includes anti-aliased edges. Measure readability only on the core.
    visible=np.abs(np.asarray(output.convert('L'),dtype=np.int16)-np.asarray(clean.convert('L'),dtype=np.int16))
    assigned=np.zeros_like(target)
    for reg in page['regions']:
        if reg.get('action','translate')!='translate':
            continue
        key=reg['id']
        for i,line in enumerate(reg.get('lines',[]),1):
            l,t,r,b=layout.rect(line)
            crop=np.s_[t:b,l:r]
            bad=mismatch[crop] & target[crop]
            if bad.any():
                flag('error','partial_or_missing_lettering',key,dict(line=i,pixels=int(bad.sum())))
            core=alpha[crop]>=160
            weak=core & (visible[crop]<50)
            if not core.any() or weak.sum()>.07*core.sum():
                flag('error','low_letter_contrast',key,dict(line=i,weak=int(weak.sum()),core=int(core.sum())))
            if (assigned[crop]&target[crop]).any():
                flag('error','overlapping_print_lines',key,i)
            assigned[crop]=True
    if (target&~assigned).any():
        flag('error','unlogged_letter_alpha')
    checked.append('decoded_print_and_contrast')

def legacy_support(page,output,load,flag,checked):
    """Evidence for older lossless exports with a binary target mask but no stored alpha."""
    clean=load('cleaned','RGB')
    target=load('target_ink','L')
    if target.size!=output.size or clean.size!=output.size or any(target.histogram()[1:255]):
        flag('review','legacy_ink_mask_invalid')
        return
    painted=np.any(np.asarray(clean)!=np.asarray(output.convert('RGB')),axis=2)
    planned=np.asarray(target)>0
    for reg in page['regions']:
        if reg.get('action','translate')!='translate':
            continue
        for i,line in enumerate(reg.get('lines',[]) or [],1):
            l,t,r,b=layout.rect(line)
            crop=np.s_[t:b,l:r]
            count=int(planned[crop].sum())
            missing=int((planned[crop] & ~painted[crop]).sum())
            if not count or missing>=max(3,.09*count):
                flag('review','legacy_partial_lettering',reg['id'],dict(line=i,missing=missing,planned=count))
    checked.append('legacy_target_support_only')
