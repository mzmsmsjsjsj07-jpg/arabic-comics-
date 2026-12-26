"""Conservative Arabic address checks. No automatic rewrites."""
import re
import unicodedata
from functools import lru_cache

def plain(s):
    return ''.join(c for c in unicodedata.normalize('NFKC',s)
                   if c!='ـ' and unicodedata.category(c) not in ('Mn','Cf'))

# Distinct, common MSA forms. Exclude ambiguous nouns such as مسكين and حزين.
pairs = [
    ('تسمح','تسمحين'),('تتوقع','تتوقعين'),
    ('تستمع','تستمعين'),('تسأل','تسألين'),
    ('اصبر','اصبري'),
    ('أعطني','أعطيني'),('سامحني','سامحيني'),
    ('اتبعني','اتبعيني'),
    ('تثق','تثقين'),('توافق','توافقين'),
    ('تكره','تكرهين'),('تبحث','تبحثين'),('تعمل','تعملين'),
    ('تشعر','تشعرين'),('تحب','تحبين'),('تبدو','تبدين'),
    ('اطمئن','اطمئني'),('ابتسم','ابتسمي'),('أجب','أجيبي'),
    ('دعني','دعيني'),
    ('تراجع','تراجعي'),('ارجع','ارجعي'),('لا تتحرك','لا تتحركي'),
    ('تعلم','تعلمين'),('تعرف','تعرفين'),('تفهم','تفهمين'),('تريد','تريدين'),
    ('تظن','تظنين'),('تقول','تقولين'),('تفعل','تفعلين'),('تتذكر','تتذكرين'),
    ('تستطيع','تستطيعين'),('تسمع','تسمعين'),('ترى','ترين'),('تخفي','تخفين'),
    ('تذهب','تذهبين'),('تصدق','تصدقين'),('تحاول','تحاولين'),('تنتظر','تنتظرين'),
    ('تحتاج','تحتاجين'),('تعتقد','تعتقدين'),('تتكلم','تتكلمين'),('تخاف','تخافين'),
    ('انظر','انظري'),('انتظر','انتظري'),('اسمع','اسمعي'),('اذهب','اذهبي'),
    ('تعال','تعالي'),('خذ','خذي'),('احذر','احذري'),('اصمت','اصمتي'),
    ('توقف','توقفي'),('أسرع','أسرعي'),('كن','كوني'),('ابق','ابقي'),
    ('لا تقلق','لا تقلقي'),('لا تخف','لا تخافي'),('لا تفعل','لا تفعلي'),
    ('لا تذهب','لا تذهبي'),('لا تنس','لا تنسي'),('اترك','اتركي'),('ساعد','ساعدي'),('ابتعد','ابتعدي'),('احترس','احترسي'),('اجلس','اجلسي'),('افتح','افتحي'),('أغلق','أغلقي'),('تفضل','تفضلي'),('اقترب','اقتربي'),('أخبرني','أخبريني'),('تظنني','تظنينني'),('لا تبك','لا تبكي')
]
descriptors='كتوم مستعد متأكد واثق خائف سعيد آسف غاضب مصاب متعب مشغول مجنون مخطئ قلق وحيد جاهز متوتر محق مذعور متأخر فخور محظوظ حزين متحمس جاد مسؤول بخيل مستاء متفاجئ محبط مرتبك شجاع هادئ مصدوم صادق متردد مستيقظ متعاون'.split()
forms={'m':'أنتَ','f':'أنتِ','dual':'أنتما','mp':'أنتم','fp':'أنتن'}

def cues(text):
    raw=unicodedata.normalize('NFKC',text).replace('ـ','')
    for m in re.finditer(r'(?<!\w)(?:[وف])?(أنت|كنت|لست|أصبحت|قلت|فعلت|ذهبت|رأيت|عليك|لك|منك|بك|إليك|معك|إنك|أنك|لأنك|حالك|نفسك)([َِ])(?!\w)',raw):
        yield ('m' if m[2]=='َ' else 'f'),m[0],m[0][:-1]
    s=' '.join(plain(raw).split())
    for male,female in pairs:
        if male.startswith('ت') and female.endswith('ين') and male not in ('ترى','تخاف','تحتاج'):
            for m in re.finditer(r'(?<!\w)(?:لم|لن|كي|أن)\s+('+re.escape(female[:-1])+r')(?!\w)',s):
                yield 'f',m[1],{'m':male,'f':m[1]}
    for key in ('dual','mp','fp'):
        if re.search(r'(?<!\w)[وف]?'+forms[key]+r'(?!\w)',s):
            yield key,forms[key],None
    for male,female in pairs:
        for sex,word in [('m',male),('f',female)]:
            for found in re.finditer(r'(?<!\w)([وف]?)'+word+r'(ني|ها|هم|ه|نا)?(?!\w)',s):
                prefix=s[:found.start()].strip()
                if re.search(r'(?:^|\s)(?:هي|أنها|إنها|لأنها|مَن)$',prefix):
                    continue
                # Bare تـ can refer to a woman in third person. Require a direct cue.
                if sex=='m' and female.endswith('ين') and not re.search(
                        r'(?:^|\s)[وف]?(?:كما|أنت|إنك|أنك|هل|ألا|ماذا|لماذا|كيف|أين|متى|ماذا كنت)$',prefix):
                    continue
                if word in ('تفعل','تذهب') and prefix.endswith('لا'):
                    continue
                if sex=='m' and re.search(r'(?:^|\s)(?:لم|لن|أن|كي)$',prefix):
                    continue
                suffix=found[2] or ''
                yield sex,found[0],{'m':found[1]+male+suffix,'f':found[1]+female+suffix}
    for m in re.finditer(r'(?<!\w)(?:[وف])?(?:أنت|إنك|هل أنت|لأنك|أنك|لكنك)\s+('+'|'.join(descriptors)+r')(ة?)(?!\w)',s):
        yield ('f' if m[2] else 'm'),m[1]+m[2],{'m':m[1],'f':m[1]+'ة'}

@lru_cache(maxsize=1024)
def cached_cues(text):
    # Cache only literal linguistic features. Cast and expected roles vary per turn.
    return tuple(cues(text))

def named_listener(cast,text):
    """Use only explicit, unambiguous forms after the vocative particle."""
    names={}
    for ref,person in cast.items():
        aliases=person.get('vocatives',[])
        if not isinstance(aliases,list) or not all(isinstance(x,str) and plain(x).strip() for x in aliases):
            raise ValueError('Use a list of unambiguous Arabic vocatives for '+ref)
        for name in aliases:
            names.setdefault(plain(name).strip(),set()).add(ref)
    for hit in re.finditer(r'(?<!\w)يا\s+([^،؟!.…,:؛\n]{1,64})(?=[،؟!.…,:؛\n]|$)',plain(text)):
        name=hit[1].strip()
        matches=names.get(name,set())
        if len(matches)==1:
            yield next(iter(matches)),name

def audit(doc,row,page,flag):
    cast=doc.get('cast',{})
    turns=row.get('turns',{})
    anchors=row.get('anchors',{})
    for r in page['regions']:
        if r.get('action','translate')!='translate':
            continue
        key=r['id']
        a=anchors.get(key,{})
        turn=a.get('turn',r.get('turn'))
        if a.get('turn') and r.get('turn') and a['turn']!=r['turn']:
            flag('review','changed_turn',key)
        if turn and turn not in turns:
            flag('review','unknown_turn',key,turn)
            continue
        context=turns.get(turn,{})
        def field(name):
            vals=[d[name] for d in (context,a,r) if d.get(name)]
            if len(set(vals))>1:
                flag('review','conflicting_'+name,key,vals)
            return vals[0] if vals else None
        who=field('speaker')
        to=field('addressee')
        wanted=field('address')
        expected=cast.get(to,{}).get('address')
        if wanted and expected and expected!=wanted:
            flag('review','cast_address_conflict',key,to)
        expected=expected or wanted
        text=r.get('ar','')
        signals=cached_cues(text)
        # كوني can mean "my being" as well as the feminine imperative of كان.
        # Keep the imperative check unless the source supports a first-person clause.
        source=r.get('src','')
        if (re.search(r"\b(?:I(?:['’]m|\s+am)|my\s+being)\b",source,re.I)
                and not re.search(r"\b(?:you|your|be)\b",source,re.I)
                and re.search(r'(?<!\w)[وف]?كوني\s+(?:ال|من\s)',plain(text))):
            signals=[hint for hint in signals if hint[1] not in ('كوني','وكوني','فكوني')]
        for ref,word in named_listener(cast,text):
            if to and to!=ref:
                flag('review','named_listener_mismatch',key,dict(assigned=to,called=ref,found=word))
            elif not to and doc.get('require_address'):
                flag('review','confirm_named_listener',key,dict(called=ref,found=word))
        if signals or re.search(r"\byou(?:r|rs|rself|rselves)?\b",r.get('src',''),re.I):
            if doc.get('require_address') and (not who or not to or not expected):
                flag('review','confirm_speaker_and_addressee',key)
        speaker_form=cast.get(who,{}).get('address')
        # A bare past verb may have either subject. Only use it when the
        # source begins with an explicit second-person subject.
        src=r.get('src','').strip()
        past=re.match(r"^(?:well[, ]+)?you(?:['’](?:ve|re)|\b)",src,re.I)
        if past and expected in ('m','f'):
            pattern=r'^(?:لقد |قد )?(?:أصبحت|كنت|صرت|لست|بدوت)\s+(?:جدا\s+)?('+'|'.join(descriptors)+r')(ة|ا)?(?!\w)'
            hit=re.search(pattern,plain(text).replace('…',' ').replace('...',' ').strip().replace('  ',' '))
            if hit and (hit[2]=='ة')!=(expected=='f'):
                flag('review','address_predicate_mismatch',key,dict(addressee=to,found=hit[0],
                     suggestion=hit[1]+('ة' if expected=='f' else 'ًا')))
        if doc.get('require_address') and (not who or speaker_form not in forms):
            first=r'^(?:أنا|إني|إنني|لأنني|لكنني)\s+(?:'+'|'.join(descriptors)+r')(?:ة|ا)?(?!\w)'
            if re.search(first,plain(text)):
                flag('review','confirm_speaker_form',key,who)
        if speaker_form in ('m','f'):
            for m in re.finditer(r'(?<!\w)[وف]?(?:أنا|إنني|إني|لأنني|لكنني|لست|كنت|أصبحت)\s+('+'|'.join(descriptors)+r')(ة|ا)?(?!\w)',plain(text)):
                # Bare كنت/لست can mean you. Require first-person evidence.
                if m[0].lstrip('وف').startswith(('كنت','لست','أصبحت')) and not re.search(
                        r"\bI(?:\s+(?:was|am|became)|['’]m)\b",r.get('src',''),re.I):
                    continue
                if (m[2]=='ة')!=(speaker_form=='f'):
                    flag('review','speaker_agreement',key,dict(speaker=who,found=m[0],
                         suggestion=m[1]+('ة' if speaker_form=='f' else '')))
        if not expected:
            continue
        if expected not in forms:
            flag('review','unknown_address',key,expected)
            continue
        # Detached plural and dual pronouns were checked by cues(). Also
        # recognize common attached address forms. لكن is usually a conjunction.
        for match in re.finditer(r'(?<!\w)[وف]?(علي|إلي|مع|من|ل|ب|إن|لأن|حال|نفس|عند|أمام)(كما|كم|كن)(?!\w)',plain(text)):
            if match[1]=='ل' and match[2]=='كن':
                continue
            actual={'كما':'dual','كم':'mp','كن':'fp'}[match[2]]
            if actual!=expected:
                flag('review','address_number_mismatch',key,dict(assigned=to,expected=expected,found=match[0]))
        for got,word,replacement in signals:
            if got==expected:
                continue
            proposal=forms[expected]
            if expected in ('m','f'):
                if isinstance(replacement,dict):
                    proposal=replacement[expected]
                elif replacement:
                    proposal=replacement+('َ' if expected=='m' else 'ِ')
            flag('review','address_mismatch',key,dict(speaker=who,addressee=to,
                 found=word,expected=expected,suggestion=proposal))
