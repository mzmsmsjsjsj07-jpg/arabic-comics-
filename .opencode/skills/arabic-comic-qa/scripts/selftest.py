"""Run synthetic regressions without network, API keys, or a real comic."""
from pathlib import Path
import argparse, copy, io, json, os, subprocess, sys, tempfile, unittest, zipfile
import numpy as np
from PIL import Image,ImageDraw,ImageFont
import fast,balloons,book,paired,qa,turbo,letter,compose,artguard
from write_lock import exclusive

ROOT=Path(__file__).resolve().parent
FONT=book.default_font()
def balloon(ink=True):
    im=Image.new('RGB',(600,400),(75,80,125))
    draw=ImageDraw.Draw(im)
    draw.ellipse((52,68,530,282),fill='white',outline='black',width=5)
    draw.line((28,302,523,380),fill='black',width=4)
    if ink:
        draw.text((300,175),'Hello!',anchor='mm',font=ImageFont.truetype(FONT,44),fill='black')
    return im

def data(im):
    stream=io.BytesIO()
    im.save(stream,format='PNG')
    return stream.getvalue()

def fixture():
    a=dict(panel='top',kind='bubble',shape='inscribed',box=[165,124,435,226],
           flat=True,minimum=20,maximum=40,pad=4,gap=3,turn='s')
    row=dict(id='p0001',verified=True,regions=['r'],turns={'s':{'speaker':'may','addressee':'peter'}},
             anchors={'r':a},panels={'top':dict(box=[0,0,600,400],shape='inscribed')})
    p=dict(id='p0001',regions=[dict(id='r',src='Hello!',ar='مرحبًا!')],canvas=[600,400])
    return dict(inventory=[row],pages=[p],cast=dict(may={'address':'f'},peter={'address':'m'}),
                canvas=[600,400],font_file=FONT,require_address=True)

class Checks(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.doc=fixture()
        self.p=self.doc['pages'][0]
        self.r=self.p['regions'][0]
        self.row=self.doc['inventory'][0]
        self.a=self.row['anchors']['r']
    def issues(self):
        return [i['code'] for i in qa.check(self.doc,self.root)['issues']]
    def test_trace_curved(self):
        import tracefit,layout
        self.a.update(shape='trace',box=[38,54,551,304])
        im=balloon()
        ss=tracefit.prepare(self.doc,im)
        plan,alpha=letter.typeset(self.doc,self.root)
        clean,out,masks=compose.compose(self.root,self.doc,im,alpha,ss)
        self.assertTrue(plan['ready'])
        self.assertNotEqual(im.tobytes(),out.tobytes())
        self.assertTrue((np.asarray(clean)[masks['source_ink']]==255).all())
        self.assertFalse(layout.interior(self.a)[0,0])
        self.assertFalse(masks['mask'][280:].any())
    def test_trace_yellow(self):
        a=np.full((90,260,3),[249,240,9],dtype='uint8')
        a[20:53,40:55]=8
        ink,bg=compose.glyphs(a,np.ones((90,260),bool),'note',True)
        self.assertTrue(ink[20:53,40:55].all())
        a[18:30,80:120]=[240,0,0]
        self.assertRaises(ValueError,compose.glyphs,a,np.ones((90,260),bool),'note',True)
    def test_pronoun_cache(self):
        self.r.update(src='You know it, Peter.')
        self.r.pop('ar')
        pending=turbo.restore(self.doc,self.root)
        q=turbo.batch(self.doc,pending,1)
        reply=dict(batch=q['batch'],pages={'p0001':{'r':'كما تعلمين يا بيتر.'}})
        with self.assertRaisesRegex(ValueError,'address_mismatch'):
            turbo.save(self.doc,self.root,pending,1,reply)
        self.assertFalse((self.root/'translations').exists())
        reply['pages']['p0001']['r']='كما تعلم يا بيتر.'
        self.assertEqual(turbo.save(self.doc,self.root,pending,1,reply)['saved_regions'],1)
    def test_predicate(self):
        self.r.update(src="You've been secretive.",ar='لقد أصبحتَ… كتومة جدًا.')
        self.assertIn('address_predicate_mismatch',self.issues())
        self.r.update(ar='لقد أصبحتَ… كتومًا جدًا.')
        self.assertFalse(self.issues())
    def test_trace_no_art(self):
        import tracefit
        self.a.update(shape='trace',kind='art')
        self.assertRaises(ValueError,tracefit.prepare,self.doc,balloon())
    def test_hidden_reply(self):
        import tracefit
        self.a.update(shape='trace',lobe=[160,110,430,235])
        im=balloon()
        ImageDraw.Draw(im).text((470,175),'?!',anchor='mm',font=ImageFont.truetype(FONT,32),fill='black')
        ss=tracefit.prepare(self.doc,im)
        alpha=letter.typeset(self.doc,self.root)[1]
        with self.assertRaisesRegex(ValueError,'omitted reply'):
            compose.compose(self.root,self.doc,im,alpha,ss)
    def test_two_bodies_one_hint(self):
        import tracefit
        im=Image.new('RGB',(600,400),'black')
        draw=ImageDraw.Draw(im)
        for x in (170,415):
            draw.ellipse((x-105,70,x+105,265),fill='white')
            draw.text((x,175),'Gone?',anchor='mm',font=ImageFont.truetype(FONT,32),fill='black')
        draw.rectangle((258,160,330,175),fill='white')
        self.a.update(shape='trace',box=[70,85,510,260])
        with self.assertRaisesRegex(ValueError,'joined replies'):
            tracefit.prepare(self.doc,im)
    def test_no_blanket_negation_exception(self):
        self.r.update(src='I could not win.',ar='لو واجهته لما فزت.')
        self.assertNotIn('check_negation',self.issues())
        self.r.update(ar='استطعت الفوز.')
        self.assertIn('check_negation',self.issues())
    def test_split_turns(self):
        import tracefit
        im=balloon(False)
        draw=ImageDraw.Draw(im)
        self.row['regions']=[]
        self.row['anchors']={}
        self.p['regions']=[]
        for i,x in enumerate((182,402)):
            k=str(i)
            draw.text((x,175),'Gone!' if not i else 'Gone?',anchor='mm',font=ImageFont.truetype(FONT,32),fill='black')
            box=[x-90,127,x+90,220]
            self.row['regions'].append(k)
            self.row['anchors'][k]=dict(self.a,box=box,lobe=box,shape='trace')
            self.p['regions'].append(dict(id=k,src='Gone!' if not i else 'Gone?',ar='رحل!' if not i else 'رحل؟'))
        ss=tracefit.prepare(self.doc,im)
        plan,alpha=letter.typeset(self.doc,self.root)
        clean,out,masks=compose.compose(self.root,self.doc,im,alpha,ss)
        self.assertEqual(len(plan['render_log']),2)
        for x in (182,402):
            self.assertTrue(masks['target_ink'][:,x-90:x+90].any())
            self.assertTrue(masks['source_ink'][:,x-90:x+90].any())
    def test_source_disjoint(self):
        self.a.update(source_box=[60,80,110,120])
        with self.assertRaisesRegex(ValueError,'Disjoint'):
            compose.compose(self.root,self.doc,balloon(),letter.typeset(self.doc,self.root)[1])
    def test_unmapped_ocr(self):
        import inventory_check
        self.p['source_hash']='synthetic'
        hit=dict(ink=[200,140,350,195],text='Hello!',seed=[205,147])
        data=dict(page=self.p['id'],source_hash='synthetic',surfaces=[hit],
                  words=[dict(text='Wait!',box=[455,99,509,121],confidence=98)])
        turbo.put(self.root/'ocr/p0001.json',data)
        missed=inventory_check.missed(self.root,self.row,self.p)
        self.assertEqual(missed[0]['code'],'unmapped_ocr_word')
        self.row['ocr_notes']={missed[0]['reference']:'Confirmed a logo'}
        self.assertFalse(inventory_check.missed(self.root,self.row,self.p))
        self.row.update(verified=False,regions=[],anchors={})
        target=self.root/'draft.json'
        inventory_check.draft(self.root,self.doc,['p0001'],target)
        item=turbo.read(target)[0]
        self.assertFalse(item['verified'])
        self.assertEqual(item['items'][0]['action'],'review')
        self.assertRaises(ValueError,inventory_check.draft,self.root,self.doc,['p0001'],target)
    def test_trace_release(self):
        d=self.root/'trace'
        src=self.root/'test.cbz'
        with zipfile.ZipFile(src,'w') as z:
            z.writestr('1.png',data(balloon()))
        self.cli('init',src,d,'--font',FONT)
        doc=turbo.read(d/'book.json')
        self.a.update(shape='trace',box=[50,70,532,280])
        doc['inventory'][0]=self.row
        doc['pages'][0]['regions']=[self.r]
        turbo.put(d/'book.json',doc)
        result=self.cli('build',d)
        self.assertEqual(result['processed'],1)
        rec=turbo.read(d/'proofs/p0001/receipt.json')
        self.cli('approve',d,'p0001',rec['approval'])
        self.assertTrue(self.cli('coverage',d)['ready_for_complete'])
        self.cli('pack',d,self.root/'localized.cbz','--complete')
        self.assertTrue(self.cli('verify',d,self.root/'localized.cbz','--complete')['verified'])
        turbo.put(d/'ocr/p0001.json',dict(words=[]))
        self.assertFalse(self.cli('coverage',d)['ready_for_complete'])
        self.cli('pack',d,self.root/'stale.cbz','--complete',status=2)
    def source(self,im):
        self.p.update(original='src.png')
        im.save(self.root/'src.png')
        self.p.update(source_hash=turbo.filekey(self.root/'src.png'))
        self.doc.update(mode='pages',format='png',require_panels=True)
    def snapshot(self):
        state,report=compose.candidate(self.root,self.doc,'v')
        self.assertEqual(state,'candidate',Path(report).read_text()[:500])
        return turbo.read(self.root/'p0001.proof.json')
    def problem_codes(self,doc):
        return {i['code'] for i in qa.check(doc,self.root)['issues']}
    def test_covered_single_dot(self):
        self.source(balloon())
        doc=self.snapshot()
        page=doc['pages'][0]
        with Image.open(self.root/page['letter_alpha']) as alpha:
            y,x=np.argwhere(np.asarray(alpha)>200)[0]
        dest=self.root/page['output']
        with Image.open(dest) as stored:
            im=stored.copy()
        im.putpixel((int(x),int(y)),(255,255,255))
        im.save(dest)
        self.assertTrue({'partial_or_missing_lettering','saved_print_mismatch'}<=self.problem_codes(doc))
        self.assertIsNone(compose.receipt(self.root,self.doc,'v'))
    def test_covered_half_line(self):
        self.source(balloon())
        doc=self.snapshot()
        page=doc['pages'][0]
        dest=self.root/page['output']
        with Image.open(dest) as stored:
            im=stored.copy()
        l,t,r,b=page['regions'][0]['lines'][0]
        ImageDraw.Draw(im).rectangle((l,(t+b)//2,r,b),fill='white')
        im.save(dest)
        self.assertIn('partial_or_missing_lettering',self.problem_codes(doc))
        self.assertNotIn('empty_rendered_region',self.problem_codes(doc))
    def test_missing_alpha(self):
        self.source(balloon())
        doc=self.snapshot()
        page=doc['pages'][0]
        path=page.pop('letter_alpha')
        self.assertIn('missing_letter_alpha',self.problem_codes(doc))
        (self.root/path).write_bytes(b'altered')
        self.assertFalse(compose.receipt(self.root,self.doc,'v'))
    def test_partial_scan(self):
        from occlusion import suspects
        im=Image.new('RGB',(800,700),'#142345')
        d=ImageDraw.Draw(im)
        for x0,color in [(64,'white'),(412,'#ffdf20')]:
            d.rectangle((x0,164,x0+222,276),fill=color)
            for x in range(x0+13,x0+214,18):
                d.rectangle((x,182,x+8,195),fill='black')
        copy=im.tobytes()
        hits=suspects(im)
        self.assertEqual({x['background'] for x in hits},{'paper','yellow'})
        self.assertEqual(copy,im.tobytes())
        self.assertEqual(suspects(balloon(False)),[])
    def test_art_smooth_setup(self):
        self.art_setup()
        doc=self.snapshot()
        page=doc['pages'][0]
        self.assertEqual(page['print_colors']['r'],'white')
        with Image.open(self.root/page['cleaned']) as base:
            clean=np.asarray(base)
        with Image.open(self.root/page['original']) as orig:
            raw=np.asarray(orig)
        self.assertTrue(np.all(np.abs(clean.astype(float)-self.base)<=1))
        self.assertTrue(np.array_equal(clean[~self.mask],raw[~self.mask]))
        self.assertFalse(self.problem_codes(doc))
    def art_setup(self):
        self.a.update(kind='art',box=[327,118,530,224],zone=[72,68,550,276],ink_color='auto')
        self.p.update(art_ink='old.png',protected='avoid.png',art_repair='smooth')
        y,x=np.indices((400,600))
        self.base=np.stack([20+x//24,35+y//12,74+x//14],axis=2).astype('uint8')
        self.base[96:99,83:440]=0
        self.mask=np.zeros_like(x,dtype=bool)
        for i in range(123,252,36):
            self.mask[135:170,i:i+4]=True
            self.mask[166:170,i:i+20]=True
        protected=np.zeros_like(self.mask)
        protected[96:99,83:440]=True
        for key,v in [('old.png',self.mask),('avoid.png',protected)]:
            Image.fromarray(v.astype('uint8')*255).save(self.root/key)
        im=self.base.copy()
        im[self.mask]=251
        self.source(Image.fromarray(im))
    def test_reject_art_texture(self):
        self.art_setup()
        with Image.open(self.root/'src.png') as old:
            im=old.copy()
        ImageDraw.Draw(im).line((121,136,121,177),fill='red',width=2)
        self.source(im)
        status,report=compose.candidate(self.root,self.doc,'v')
        self.assertEqual(status,'review')
        self.assertIn('texture or contours',Path(report).read_text())
        self.assertFalse((self.root/'proofs/p0001/page.png').exists())
    def test_dark_on_dark(self):
        self.art_setup()
        self.a.update(ink_color='black')
        self.base[:]=18
        im=self.base.copy()
        im[self.mask]=255
        self.source(Image.fromarray(im))
        status,report=compose.candidate(self.root,self.doc,'v')
        self.assertEqual(status,'review')
        self.assertIn('low_letter_contrast',Path(report).read_text())
    def test_single_flat_rectangle_rejected(self):
        self.art_setup()
        self.mask[:]=False
        self.mask[160:200,150:295]=True
        Image.fromarray(self.mask.astype('uint8')*255).save(self.root/'old.png')
        self.assertEqual(compose.candidate(self.root,self.doc,'v')[0],'review')
    def test_named_mismatch(self):
        self.doc['cast']['peter']['vocatives']=['بيتر']
        self.r.update(src='Wait, Peter!',ar='انتظر يا بيتر!')
        self.assertFalse(self.issues())
        self.row['turns']['s'].update(addressee='may',speaker='peter')
        self.r['ar']='انتظري يا بيتر!'
        self.assertIn('named_listener_mismatch',self.issues())
        self.r['ar']='رأيت بيتر.'
        self.assertNotIn('named_listener_mismatch',self.issues())
    def test_number_address(self):
        self.r.update(src='How are you?',ar='كيف حالكما؟')
        self.assertIn('address_number_mismatch',self.issues())
        self.r['ar']='لكن ماذا عنك؟'
        self.assertNotIn('address_number_mismatch',self.issues())
    def two_pages(self):
        self.r.pop('ar')
        self.doc['inventory'].append(dict(copy.deepcopy(self.row),id='p0002'))
        self.doc['pages'].append(dict(copy.deepcopy(self.p),id='p0002'))
        pending=turbo.restore(self.doc,self.root)
        q=turbo.batch(self.doc,pending,10)
        return pending,dict(batch=q['batch'],pages={'p0001':{'r':'انتظري!'},'p0002':{'r':'مرحبًا!'}})
    def test_save_valid_only(self):
        pending,answer=self.two_pages()
        self.assertRaises(ValueError,turbo.save,self.doc,self.root,pending,10,answer)
        self.assertFalse((self.root/'translations').exists())
        result=turbo.save(self.doc,self.root,pending,10,answer,True)
        self.assertEqual(result['saved_ids'],['p0002'])
        self.assertIn('address_mismatch',result['review']['p0001'])
        again=turbo.restore(self.doc,self.root)
        self.assertEqual([r['id'] for r in again],['p0001'])
        q=turbo.batch(self.doc,again,10)
        self.assertEqual(q['following'][0][1],'مرحبًا!')
        self.assertRaises(ValueError,turbo.save,self.doc,self.root,again,10,answer,True)
    def test_save_unknown_page(self):
        pending,answer=self.two_pages()
        answer['pages']['pXYZ']={}
        self.assertRaises(ValueError,turbo.save,self.doc,self.root,pending,10,answer,True)
        self.assertFalse((self.root/'translations').exists())
    def test_page_cache(self):
        self.doc['translation_scope']='page'
        self.r.update(src='Hello, Peter!')
        self.doc['glossary']={'Peter':['بيتر']}
        self.two_pages()
        self.doc['pages'][1]['regions'][0]['src']='Hello!'
        pending=turbo.restore(self.doc,self.root)
        q=turbo.batch(self.doc,pending,10)
        answer=dict(batch=q['batch'],pages={p['id']:{'r':'مرحبًا!'} for p in pending})
        turbo.save(self.doc,self.root,pending,10,answer)
        self.doc['glossary']['Peter']=['بيتر باركر']
        self.doc['cast']['other']={'address':'mp'}
        self.assertEqual([p['id'] for p in turbo.restore(self.doc,self.root)],['p0001'])
    def test_dry_run_multiple_errors(self):
        import preflight
        self.source(balloon())
        self.r.pop('ar')
        self.assertFalse(preflight.inspect(self.root,self.doc)['issues'])
        self.a.update(shape='trace',box=[0,8,32,35])
        self.row['anchors']['bad']=dict(self.a,box=[551,12,575,28])
        self.row['regions'].append('bad')
        self.p['regions'].append(dict(self.r,id='bad'))
        report=preflight.inspect(self.root,self.doc)
        self.assertEqual({i['region'] for i in report['issues']},{'r','bad'})
        self.assertFalse((self.root/'proofs').exists())
    def test_review_still_pending(self):
        path=self.root/'book.json'
        self.r.update(action='review',reason='Check reading')
        turbo.put(path,self.doc)
        for operation in ['next','export']:
            result=subprocess.run([sys.executable,str(ROOT/'turbo.py'),operation,str(path)],capture_output=True)
            if operation=='next':
                self.assertEqual(json.loads(result.stdout)['unresolved'],{'p0001':['r']})
            self.assertNotEqual(result.returncode,0)
    def test_screenshot_blocked(self):
        self.source(balloon())
        self.row['source_type']='photo'
        status,report=compose.candidate(self.root,self.doc,'v')
        self.assertEqual(status,'review')
        self.assertIn('reference_only_verify_original',Path(report).read_text())
    def test_skip_retained_trace(self):
        import tracefit
        self.r.update(action='keep',reason='Logo')
        self.a.update(shape='trace',kind='logo',required=False)
        self.assertIsNone(tracefit.prepare(self.doc,balloon()))
    def test_first_person_noun(self):
        self.r.update(src="The fact that I'm the only one who knows.",ar='وكوني الوحيد الذي يعرف.')
        self.assertNotIn('address_mismatch',self.issues())
        self.r.update(src='Be the only one!',ar='كوني الوحيدة!')
        self.assertIn('address_mismatch',self.issues())
    def test_clean_paper_chroma(self):
        rgb=np.full((84,210,3),[248,241,105],dtype=np.uint8)
        rgb[25:45,61:67]=9
        rgb[25:45,67:69]=[250,243,165]
        rgb[25:45,91:93]=[250,243,128]
        ink,_=compose.glyphs(rgb,np.ones((84,210),bool),'sample',True)
        self.assertTrue(ink[25:45,67:69].all())
        self.assertFalse(ink[:,91:93].any())
    def test_paired_partial_overlay(self):
        raw=Image.new('RGB',(800,700),'#262a63')
        d=ImageDraw.Draw(raw)
        d.rectangle((120,164,342,276),fill='white')
        for x in range(133,334,18):
            d.rectangle((x,182,x+8,214),fill='black')
            d.rectangle((x,240,x+8,260),fill='black')
        out=raw.copy()
        ImageDraw.Draw(out).rectangle((120,196,342,276),fill='white')
        self.assertTrue(paired.paired_patches(raw,out))
        self.assertFalse(paired.paired_patches(out,out))
    def test_legacy_partial_ink(self):
        self.source(balloon())
        doc=self.snapshot()
        page=doc['pages'][0]
        page.pop('proof_version')
        page.pop('letter_alpha')
        self.assertNotIn('legacy_partial_lettering',self.problem_codes(doc))
        dest=self.root/page['output']
        with Image.open(dest) as source:
            im=source.copy()
        l,t,r,b=page['regions'][0]['lines'][0]
        ImageDraw.Draw(im).rectangle((l,(t+b)//2,r,b),fill='white')
        im.save(dest)
        self.assertIn('legacy_partial_lettering',self.problem_codes(doc))
    def test_proof_scope(self):
        self.doc.update(translation_scope='page',glossary={'Nothing':['لا شيء']})
        first=book.common_job(self.doc,0)
        self.doc['glossary']['Peter']=['بيتر']
        self.doc['cast']['unused']={'address':'f'}
        self.assertEqual(first,book.common_job(self.doc,0))
        self.doc['glossary']['Hello']=['أهلًا']
        self.assertNotEqual(first,book.common_job(self.doc,0))
    def test_auto_partition(self):
        import tracefit,preflight
        im=balloon(False)
        draw=ImageDraw.Draw(im)
        self.row.update(regions=[],anchors={})
        self.p['regions']=[]
        for k,x in [('a',182),('b',402)]:
            draw.text((x,175),'Wait!',anchor='mm',font=ImageFont.truetype(FONT,32),fill='black')
            self.row['regions'].append(k)
            self.row['anchors'][k]=dict(self.a,box=[x-90,127,x+90,220],shape='trace')
            self.p['regions'].append(dict(id=k,src='Wait!',ar='انتظر!'))
        self.source(im)
        self.assertFalse(preflight.inspect(self.root,self.doc)['issues'])
        ss=tracefit.prepare(self.doc,im)
        self.assertTrue(all(a.get('auto_lobe') for a in self.row['anchors'].values()))
        plan,alpha=letter.typeset(self.doc,self.root)
        clean,out,m=compose.compose(self.root,self.doc,im,alpha,ss)
        for x in [182,402]:
            self.assertTrue(m['target_ink'][:,x-90:x+90].any())
    def test_no_guess_overlapping_hints(self):
        import tracefit,surfaces
        info=surfaces.identify(balloon())
        a=dict(seed=[220,160],box=[153,155,271,200],source_box=[162,156,262,195],traced=True)
        b=dict(a,box=[230,155,351,200],seed=[314,160])
        tracefit.partition(info,dict(a=a,b=b),['a','b'])
        self.assertNotIn('lobe',a)
        self.assertNotIn('lobe',b)
    def test_no_cached_trace_input(self):
        import tracefit
        self.a.update(shape='trace',recovery={})
        self.assertRaisesRegex(ValueError,'precomputed',tracefit.prepare,self.doc,balloon())
    def test_specks_preserve_color(self):
        rgb=np.full((48,48,3),255,np.uint8)
        rgb[12,12]=186
        rgb[22,22]=[245,12,10]
        rgb[30,30]=16
        m=compose.paper_specks(rgb,rgb.min(2)<255,np.array([250,250,250]))
        self.assertTrue(m[12,12])
        self.assertEqual(m.sum(),1)
    def test_large_pale_patch_blocks(self):
        rgb=np.full((48,48,3),255,np.uint8)
        rgb[12:20,12:20]=187
        self.assertFalse(compose.paper_specks(rgb,rgb.min(2)<255,np.array([250,250,250])).any())
    def test_no_blanket_mask(self):
        Image.new('L',(600,400),255).save(self.root/'features.png')
        self.p.update(protected='features.png',protection_reason='figure')
        self.assertRaises(ValueError,compose.reviewed_art,self.root,self.p,(600,400),np.zeros((400,600),bool))
    def test_protection_blocks_edit(self):
        import tracefit,preflight
        im=balloon()
        self.source(im)
        self.a.update(shape='trace')
        mask=np.zeros((400,600),dtype=bool)
        mask[140:205,190:408]=np.asarray(im.convert('L'))[140:205,190:408]<80
        Image.fromarray(mask).save(self.root/'features.png')
        self.p.update(protected='features.png',protection_reason='incorrectly included source text')
        self.assertTrue(preflight.inspect(self.root,self.doc)['issues'])
        ss=tracefit.prepare(self.doc,im)
        with self.assertRaisesRegex(ValueError,'protected'):
            compose.compose(self.root,self.doc,im,letter.typeset(self.doc,self.root)[1],ss)
    def test_incomplete_inventory(self):
        self.row.update(verified=False)
        report=book.coverage(self.root,self.doc,'v')
        self.assertEqual(report['mapped_pages'],0)
        self.assertEqual(report['approved_percent'],0)
        self.assertRaises(ValueError,book.require_complete,report)
    def test_retained_not_translated(self):
        self.r.update(action='keep',reason='logo')
        report=book.coverage(self.root,self.doc,'v')
        self.assertEqual(report['retained'],{'p0001':['r']})
        self.assertEqual(report['translated_items'],0)
        self.assertRaises(ValueError,book.require_complete,report)
    def test_missed_source_in_local_field(self):
        import tracefit,surfaces
        info=surfaces.identify(balloon())
        handle=('r',(1,1),(1,1,8,8))
        info.footprints[handle]=((12,17,16,20),np.ones((3,4),bool))
        blank=np.zeros((400,600),bool)
        self.assertRaisesRegex(ValueError,'omitted reply',tracefit.check_coverage,info,{handle:['r']},blank,blank)
    def test_leak_to_margin(self):
        import tracefit
        im=balloon()
        draw=ImageDraw.Draw(im)
        draw.rectangle((0,0,15,399),fill='white')
        draw.rectangle((10,170,68,176),fill='white')
        self.a.update(shape='trace',box=[62,86,510,265])
        info=tracefit.prepare(self.doc,im)
        self.assertTrue(self.a['recovery']['bounded'])
        self.assertIn('look_beyond_field_for_replies',tracefit.inspection_points(self.row)['r'])
        plan,alpha=letter.typeset(self.doc,self.root)
        clean,out,masks=compose.compose(self.root,self.doc,im,alpha,info)
        self.assertFalse(masks['mask'][:,:70].any())
        self.assertTrue(masks['target_ink'].any())
    def test_male(self):
        self.r.update(src='Well, you know...',ar='حسنًا، كما تعلمين...')
        self.assertIn('address_mismatch',self.issues())
        self.r['ar']='حسنًا، كما تعلم...'
        self.assertFalse(self.issues())
    def test_speaker_alone(self):
        self.row['turns']['s'].pop('addressee')
        self.r.update(src='I am worried.',ar='أنا قلق.')
        self.assertIn('speaker_agreement',self.issues())
        self.r['ar']='أنا قلقة.'
        self.assertFalse(self.issues())
    def test_two_voices(self):
        self.r.update(src='I am worried about you. Are you ready?',ar='أنا قلقة عليكَ. هل أنتَ مستعد؟')
        self.assertFalse(self.issues())
        self.r['ar']='لم تذهبي'
        self.assertIn('address_mismatch',self.issues())
    def test_second_cue(self):
        self.row['turns']['s'].update(speaker='peter',addressee='may')
        self.r['ar']='هي تعلم، وأنت تعلم.'
        self.assertIn('address_mismatch',self.issues())
    def test_detect_new_blank(self):
        old,new=[balloon(x).convert('L') for x in [True,False]]
        self.assertTrue(balloons.compare_light(old,new)[0])
        self.assertFalse(balloons.compare_light(new,new)[0])
        self.assertTrue(balloons.compare_light(new,new)[1])
    def test_lost_small_reply(self):
        a=balloon(False).convert('L')
        self.assertEqual(balloons.measure(a,[187,163,226,191],a)['state'],'blank_suspect')
    def test_wrong_target(self):
        self.r['target_id']='x'
        self.assertIn('wrong_destination',self.issues())
    def test_duplicate_region(self):
        self.p['regions'].append(self.r)
        self.assertRaises(ValueError,turbo.validate,self.doc,'next')
    def test_block_overflow(self):
        self.a.update(box=[230,143,245,155])
        self.assertIsNone(letter.typeset(self.doc,self.root)[1])
    def test_keep_protected(self):
        self.r.update(action='keep',reason='short')
        self.assertIn('required_balloon_skipped',self.issues())
    def test_collision(self):
        self.p['reserved']=[self.a['box']]
        self.assertIsNone(letter.typeset(self.doc,self.root)[1])
    def test_reject_art(self):
        self.a.update(kind='art',zone=[150,110,455,244])
        with self.assertRaisesRegex(ValueError,'Missing masks'):
            compose.compose(self.root,self.doc,balloon(),letter.typeset(self.doc,self.root)[1])
    def test_texture(self):
        im=balloon()
        ImageDraw.Draw(im).rectangle((179,145,220,205),fill='red')
        with self.assertRaises(ValueError):
            compose.compose(self.root,self.doc,im,letter.typeset(self.doc,self.root)[1])
    def test_cache(self):
        self.r.pop('ar')
        pending=turbo.restore(self.doc,self.root)
        q=turbo.batch(self.doc,pending,10)
        answer=dict(batch=q['batch'],pages={'p0001':{'r':'مرحبًا!'}})
        turbo.save(self.doc,self.root,pending,10,answer)
        self.assertFalse(turbo.restore(copy.deepcopy(self.doc),self.root))
        self.row['turns']['s']['addressee']='different'
        later=turbo.restore(self.doc,self.root)
        self.assertTrue(later)
        self.assertRaises(ValueError,turbo.save,self.doc,self.root,later,10,answer)
    def test_refuse_incomplete(self):
        self.r.pop('ar')
        pending=turbo.restore(self.doc,self.root)
        q=turbo.batch(self.doc,pending,1)
        for answer in ({},{'r':''},{'r':'English'},{'r':'تجربة\u202e'}):
            with self.assertRaises(ValueError):
                turbo.save(self.doc,self.root,pending,1,dict(batch=q['batch'],pages={'p0001':answer}))
    def test_duplicate_json(self):
        f=self.root/'reply.json'
        f.write_text('{"r":"a","r":"b"}')
        self.assertRaises(ValueError,turbo.read,f)
    def test_writer_lock(self):
        with exclusive(self.root):
            with self.assertRaises(ValueError):
                with exclusive(self.root):
                    self.fail()
    def test_cbz(self):
        src=self.root/'test.cbz'
        with zipfile.ZipFile(src,'w') as z:
            for k in ['10','2','1']:
                z.writestr(k+'.png',data(balloon()))
        book.create(src,self.root/'b','natural',Path(FONT))
        doc=turbo.read(self.root/'b/book.json')
        self.assertEqual([p['member'] for p in doc['pages']],['1.png','2.png','10.png'])
        self.assertFalse(any(r['verified'] for r in doc['inventory']))
    def test_unsafe_archive(self):
        for names in [['../x.png'],['A.jpg','a.png'],['/root.png']]:
            src=self.root/'bad.cbz'
            with zipfile.ZipFile(src,'w') as z:
                for n in names:
                    z.writestr(n,b'?')
            self.assertRaises(ValueError,book.create,src,self.root/'bad','natural',None)
    def cli(self,*args,status=0):
        proc=subprocess.run([sys.executable,str(ROOT/'book.py'),*map(str,args)],capture_output=True)
        self.assertEqual(proc.returncode,status,proc.stderr.decode(errors='replace')+str(proc.stdout))
        return json.loads(proc.stdout) if proc.stdout else {}
    def test_release(self):
        src=self.root/'test.cbz'
        with zipfile.ZipFile(src,'w') as z:
            z.writestr('1.png',data(balloon()))
        d=self.root/'work'
        self.cli('init',src,d,'--font',FONT)
        f=d/'book.json'
        doc=turbo.read(f)
        doc['inventory'][0]=self.row
        doc['pages'][0]['regions']=[self.r]
        doc['cast']=self.doc['cast']
        turbo.put(f,doc)
        result=self.cli('build',d)
        self.assertEqual(result['processed'],1)
        self.assertEqual(self.cli('build',d)['cached'],1)
        proof=d/'proofs'/'p0001'
        rec=turbo.read(proof/'receipt.json')
        out=self.root/'out.cbz'
        self.cli('pack',d,out,status=2)
        self.cli('approve',d,'p0001',rec['approval'])
        self.cli('pack',d,out)
        self.assertEqual(self.cli('status',d)['chapters']['1']['approved'],1)
        self.assertTrue(self.cli('verify',d,out)['verified'])
        bad=self.root/'changed.cbz'
        with zipfile.ZipFile(out) as good,zipfile.ZipFile(bad,'w') as changed:
            changed.writestr(good.namelist()[0],data(balloon(False)))
        self.cli('verify',d,bad,status=2)
        self.assertFalse(paired.compare(src,out)['findings'])
        with Image.open(d/rec['output']) as candidate:
            original=np.asarray(balloon())
            diff=np.any(original!=np.asarray(candidate),axis=2)
            self.assertTrue(diff.any())
            diff[124:226,165:435]=False
            self.assertFalse(diff.any())
        (d/rec['output']).write_bytes(b'corrupt')
        self.cli('pack',d,self.root/'other.cbz',status=2)
        self.assertFalse((self.root/'other.cbz').exists())

    def test_yellow(self):
        a=np.full((90,250,3),[249,245,129],dtype='uint8')
        a[8:16,6:10]=[255,245,210]
        a[25:45,20:34]=10
        mask,_=compose.glyphs(a,np.ones((90,250),bool),'yellow')
        self.assertFalse(mask[8:16,6:10].any())
        self.assertTrue(mask[25:45,20:34].all())
        a[55:64,46:73]=[192,0,0]
        self.assertRaises(ValueError,compose.glyphs,a,np.ones((90,250),bool),'red')
    def test_manual_map(self):
        d=self.root/'book'
        src=self.root/'test.cbz'
        with zipfile.ZipFile(src,'w') as z:
            z.writestr('10.png',data(balloon()))
        self.cli('init',src,d,'--font',FONT)
        item=dict(self.a,**self.r,seed=[200,150])
        path=self.root/'map.json'
        turbo.put(path,[dict(id='p0001',panels={'top':[0,0,600,400]},verified=True,
                             items=[item],turns=self.row['turns'])])
        self.cli('map',d,path)
        self.cli('map',d,path,status=2)
        result=self.cli('build',d)
        self.assertEqual(result['processed'],1)
        proof=turbo.read(d/'proofs/p0001/receipt.json')
        self.cli('approve',d,'p0001',proof['approval'])
        doc=turbo.read(d/'book.json')
        doc['pages'][0]['regions'][0]['ar']='تغيّر النص.'
        turbo.put(d/'book.json',doc)
        self.cli('pack',d,self.root/'new.cbz',status=2)
    def test_gaps(self):
        self.r.pop('ar')
        for i in (2,3):
            row=copy.deepcopy(self.row)
            page=copy.deepcopy(self.p)
            row['id']=page['id']=str(i)
            if i==2:
                page['regions'][0]['ar']='مرحبًا!'
            self.doc['pages'].append(page)
            self.doc['inventory'].append(row)
        pending=turbo.restore(self.doc,self.root)
        self.assertEqual(len(pending),2)
        self.assertEqual(len(turbo.batch(self.doc,pending,10)['pages']),1)
    def test_no_unreviewed_silent(self):
        d=self.root/'book'
        src=self.root/'test.cbz'
        with zipfile.ZipFile(src,'w') as z:
            z.writestr('20.png',data(balloon(False)))
        self.cli('init',src,d,'--font',FONT)
        self.assertIn('p0001',self.cli('build',d,status=1)['review'])
        self.cli('pack',d,self.root/'new.cbz',status=2)
    def test_art_spill(self):
        im=balloon()
        original=im.convert('RGBA')
        cleaned=im.copy()
        ImageDraw.Draw(cleaned).rectangle((18,47,78,90),fill='white')
        masks=np.zeros((im.height,im.width),dtype=bool)
        errors=artguard.inspect(original,cleaned,cleaned,masks,masks,~masks)
        self.assertIn('cleanup_outside_source_ink',[e[1] for e in errors])
    def test_number(self):
        self.r.update(src='3 of them.',ar='عددهم ٥.')
        self.assertIn('check_numbers',self.issues())
    def test_duplicate_bubbles(self):
        self.row['anchors']['r2']=dict(self.a)
        self.row['regions'].append('r2')
        self.p['regions'].append(dict(self.r,id='r2'))
        self.assertIn('shared_source_box',self.issues())
    def fast_fixture(self,n=2,**settings):
        self.doc.update(settings)
        self.doc['require_address']=True
        self.row['regions']=[]
        self.row['anchors']={}
        self.p['regions']=[]
        for i in range(n):
            rid='b'+str(i)
            self.row['regions'].append(rid)
            self.row['anchors'][rid]=dict(self.a)
            self.p['regions'].append(dict(id=rid,src='You must wait!' if i==0 else 'Five minutes.'))
        self.path=self.root/'book.json'
        turbo.put(self.path,self.doc)
        return fast.step(self.path)
    def respond(self,plan,**values):
        return fast.step(self.path,dict(batch=plan['task']['batch'],ar=values))
    def test_fast_retry_single_line(self):
        plan=self.fast_fixture()
        next_plan=self.respond(plan,**{'1':'انتظري!','2':'خمس دقائق.'})
        self.assertEqual(next_plan['last'],dict(saved=1,flagged=1))
        self.assertIn('address_mismatch',next_plan['task']['repair']['1']['codes'])
        self.assertEqual(next_plan['task']['near'][0][-1],'خمس دقائق.')
        self.assertEqual(next_plan['task'],fast.step(self.path)['task'])
        self.assertEqual(self.respond(next_plan,**{'1':'انتظر!'})['stage'],'text_done')
        doc=turbo.read(self.path)
        self.assertEqual(turbo.restore(doc,self.root/'.comic-turbo'/'book.json'),[])
        self.assertEqual(doc['pages'][0]['regions'][1]['ar'],'خمس دقائق.')
    def test_fast_missing_slot(self):
        plan=self.fast_fixture()
        retry=self.respond(plan,**{'2':'خمس دقائق.'})
        self.assertEqual(retry['progress']['pending_text'],1)
        self.assertEqual(retry['task']['pages'][0]['positions'],[1])
        self.assertIn('missing_arabic',retry['task']['repair']['1']['codes'])
    def test_fast_hold_and_reset(self):
        plan=self.fast_fixture(n=1)
        retry=self.respond(plan,**{'1':'انتظري!'})
        result=self.respond(retry,**{'1':'انتظري!'})
        self.assertEqual(result['stage'],'review')
        self.assertEqual(result['progress']['held'],1)
        self.assertIn('b0',result['held']['p0001'])
        retry=fast.step(self.path,retry=True)
        self.assertEqual(self.respond(retry,**{'1':'انتظر!'})['stage'],'text_done')
    def test_fast_wrong_slot(self):
        plan=self.fast_fixture()
        self.assertRaises(ValueError,self.respond,plan,**{'7':'انتظر!','2':'خمس دقائق.'})
        self.assertEqual(fast.step(self.path),plan)
    def test_fast_stale_cast(self):
        plan=self.fast_fixture()
        self.doc['cast']['peter']['address']='f'
        turbo.put(self.path,self.doc)
        self.assertRaises(ValueError,self.respond,plan,**{'1':'انتظر!'})
        self.assertEqual(fast.step(self.path)['progress']['text_saved'],0)
    def test_fast_number_negation(self):
        self.fast_fixture()
        self.p['regions'][1]['src']='I did not wait 5 minutes.'
        turbo.put(self.path,self.doc)
        result=self.respond(fast.step(self.path),**{'1':'انتظر!','2':'انتظرت ٤ دقائق.'})
        self.assertEqual(set(result['task']['repair']['1']['codes']),{'check_numbers','check_negation'})
        self.assertEqual(self.respond(result,**{'1':'لم أنتظر ٥ دقائق.'})['stage'],'text_done')
    def test_fast_exact_dense_boundary(self):
        plan=self.fast_fixture(n=3,fast_items=1)
        self.assertEqual(len(plan['task']['pages'][0]['lines']),1)
        self.assertEqual(len(plan['task']['near']),2)
        second=self.respond(plan,**{'1':'انتظر!'})
        self.assertEqual(second['task'],fast.step(self.path)['task'])
        self.assertEqual(second['task']['pages'][0]['positions'],[2])
        self.assertRaises(ValueError,self.respond,plan,**{'1':'انتظر!'})
    def test_fast_chapter_boundaries(self):
        import speedcheck
        doc,_=speedcheck.sample(2,1)
        plan,_=fast.make_plan(doc,turbo.restore(doc,self.root),{})
        self.assertEqual(len(plan['task']['pages']),1)
        self.assertNotIn('near',plan['task'])
    def test_fast_inventory_hold(self):
        self.fast_fixture()
        self.row['verified']=False
        turbo.put(self.path,self.doc)
        status=fast.step(self.path,status=True)
        self.assertEqual(status['stage'],'review')
        self.assertEqual(status['progress']['inventory_left'],1)
    def test_fast_no_duplicate_keys(self):
        self.fast_fixture()
        proc=subprocess.run([sys.executable,str(ROOT/'fast.py'),str(self.path),'--stdin'],
            input=b'{"batch":"x","ar":{"1":"a","1":"b"}}',capture_output=True)
        self.assertEqual(proc.returncode,2)
        self.assertIn(b'Duplicate JSON',proc.stderr)
    def test_fast_stdio(self):
        req=self.fast_fixture()
        reply=dict(batch=req['task']['batch'],ar={'1':'انتظر!','2':'خمس دقائق.'})
        proc=subprocess.run([sys.executable,str(ROOT/'fast.py'),str(self.path),'--stdin'],
            input=turbo.pack(reply).encode(),capture_output=True)
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertEqual(json.loads(proc.stdout)['stage'],'text_done')
    def test_fast_hidden_counts(self):
        self.fast_fixture()
        self.p['regions'][1].update(action='review',reason='unclear')
        turbo.put(self.path,self.doc)
        plan=fast.step(self.path)
        state=self.respond(plan,**{'1':'انتظر!'})
        self.assertEqual(state['stage'],'review')
        self.assertEqual(state['progress']['held'],1)
    def test_fast_glossary(self):
        self.fast_fixture()
        self.doc.update(glossary={'minutes':['دقائق']})
        turbo.put(self.path,self.doc)
        plan=fast.step(self.path)
        self.assertEqual(plan['task']['glossary'],self.doc['glossary'])
        self.assertEqual(self.respond(plan,**{'1':'انتظر!','2':'لحظات.'})['task']['repair']['1']['codes'],['check_term'])
    def test_fast_compact_map(self):
        import inventory_check
        self.source(balloon())
        data=dict(page=self.p['id'],source_hash=self.p['source_hash'],surfaces=[
             dict(ink=[170,140,400,220],text='Hello!'),dict(ink=[0,0,11,14],text='?')])
        path=self.root/'ocr/p0001.json'
        turbo.put(path,data)
        proposal=inventory_check.compact_proposal(self.root,self.p)
        m=dict(id=self.p['id'],ref=proposal['ref'],verified=True,items=[['r002','top','bubble','s']])
        self.assertRaises(ValueError,inventory_check.expand,self.root,self.p,m)
        m['discard']={'r001':'Verified border ink'}
        item=inventory_check.expand(self.root,self.p,m)['items'][0]
        self.assertEqual((item['src'],item['turn'],item['box']),('Hello!','s',[165,135,405,225]))
        data['surfaces'][0]['text']='Hi'
        turbo.put(path,data)
        self.assertRaises(ValueError,inventory_check.expand,self.root,self.p,m)
    def test_preflight_cache(self):
        self.source(balloon())
        job=('preflight',self.root,self.doc,'v',False)
        self.assertEqual(book.work(job)[0],'checked')
        self.assertEqual(book.work(job)[0],'cached')
        path=self.root/'preflight'/'p0001.json'
        turbo.put(path,{'stamp':'wrong'})
        self.assertEqual(book.work(job)[0],'checked')
        self.a['box']=[0,0,42,42]
        self.assertEqual(book.work(job)[0],'review')
        self.assertEqual(book.work(job)[0],'review')
    def test_adaptive_growth(self):
        self.fast_fixture(70)
        for expected in (12,12,24,24):
            plan=fast.step(self.path)
            self.assertEqual(plan['controller']['line_limit'],expected)
            if expected==24:
                break
            answer={i:('انتظر!' if src.startswith('You') else 'خمس دقائق.') for i,_,src in plan['task']['pages'][0]['lines']}
            result=self.respond(plan,**answer)
            self.assertEqual(result['last']['saved'],12)
        self.assertEqual(plan['progress']['text_saved'],24)
    def test_adaptive_partial(self):
        plan=self.fast_fixture(20)
        result=self.respond(plan,**{'1':'انتظر!'})
        self.assertEqual(result['controller']['line_limit'],4)
        self.assertEqual(result['progress']['text_saved'],1)
        self.assertEqual(result['task'],fast.step(self.path)['task'])
        self.assertEqual(result['task']['pages'][0]['positions'],[2,3,4,5])
    def test_adaptive_reset(self):
        plan=self.fast_fixture()
        small=fast.step(self.path,profile='lite')
        self.assertEqual(small['controller']['line_limit'],4)
        self.assertRaises(ValueError,self.respond,plan,**{'1':'انتظر!'})
        solo=fast.step(self.path,smaller=True)
        self.assertEqual(solo['controller']['line_limit'],1)
        self.assertEqual(len(solo['task']['pages'][0]['lines']),1)
        self.assertEqual(fast.step(self.path,profile='max')['controller']['line_limit'],108)
    def test_adaptive_user_limit(self):
        self.fast_fixture(3,fast_items=2)
        self.assertEqual(fast.step(self.path,profile='max')['controller']['line_limit'],2)
    def test_plain_reordered(self):
        import adaptive
        plan=self.fast_fixture()
        body='@'+plan['task']['batch']+'\n2 | خمس دقائق.\n1 | انتظر!'
        self.assertEqual(fast.step(self.path,adaptive.decode(body))['stage'],'text_done')
        doc=turbo.read(self.path)
        turbo.restore(doc,self.root/'.comic-turbo'/'book.json')
        self.assertEqual(doc['pages'][0]['regions'][0]['ar'],'انتظر!')
    def test_plain_duplicate(self):
        import adaptive
        head='@'+'a'*24+'\n'
        for body in ('1 | انتظر!\n1 | انتظري!','انتظر!','1. انتظر!'):
            self.assertRaises(ValueError,adaptive.decode,head+body)
    def test_plain_role(self):
        import adaptive
        task=self.fast_fixture()['task']
        prompt=adaptive.prompt(task)
        self.assertIn('"to":"peter"',prompt)
        self.assertIn('@'+task['batch'],prompt)
        value=adaptive.decode('@'+task['batch']+'\n1 | انتظري!\n2 | خمس دقائق.')
        res=fast.step(self.path,value)
        self.assertIn('address_mismatch',res['task']['repair']['1']['codes'])
    def test_classic_compatible(self):
        self.fast_fixture()
        doc=turbo.read(self.path)
        pending=turbo.restore(doc,self.root)
        self.assertEqual(fast.make_plan(doc,pending,{})[0],fast.step(self.path,profile='classic'))
    def long_fixture(self):
        import speedcheck
        self.doc,self.answers=speedcheck.sample(2,50)
        self.path=self.root/'book.json'
        turbo.put(self.path,self.doc)
        return fast.step(self.path)
    def test_large_wrong_index(self):
        self.long_fixture()
        for p in self.doc['pages']:
            p.update(original='page.png',source_hash='fixture',member=p['id']+'.png',canvas=[600,400])
        turbo.put(self.root/'source-index.json',book.index(self.doc))
        self.doc['pages'].pop()
        self.doc['inventory'].pop()
        turbo.put(self.path,self.doc)
        self.assertRaisesRegex(ValueError,'structure changed',fast.step,self.path)
    def test_large_reopen(self):
        plan=self.long_fixture()
        self.assertEqual(plan['progress']['total_pages'],100)
        self.assertEqual(plan['progress']['current_pages'],['c01-p001'])
        reply={str(i+1):r for i,r in enumerate(self.answers['c01-p001'].values())}
        result=self.respond(plan,**reply)
        self.assertEqual(result['progress']['text_pages_saved'],1)
        self.assertEqual(fast.step(self.path)['task'],result['task'])
        self.assertRaises(ValueError,self.respond,plan,**reply)
        status=fast.step(self.path,status=True)
        self.assertEqual(status['next_pages'][0],'c01-p002')
        self.assertEqual(len(turbo.read(Path(status['report']))['pending_ids']),99)
    def test_large_edit_one_line(self):
        plan=self.long_fixture()
        reply={str(i+1):r for i,r in enumerate(self.answers['c01-p001'].values())}
        after=self.respond(plan,**reply)
        self.doc['pages'][0]['regions'][3]['src']='A new sentence?'
        turbo.put(self.path,self.doc)
        current=fast.step(self.path)
        self.assertEqual(current['progress']['text_saved'],11)
        self.assertEqual(current['task']['pages'][0]['positions'],[4])
        self.assertNotEqual(current['task']['batch'],after['task']['batch'])
    def test_large_partial_hold(self):
        plan=self.long_fixture()
        first=self.respond(plan,**{'1':'انتظر!'})
        self.assertEqual(first['last']['flagged'],12)
        second=self.respond(first,**{'1':'انتظر!'})
        self.assertEqual(second['progress']['held'],4)
        self.assertEqual(second['task']['pages'][0]['positions'][0],5)
        resumed=fast.step(self.path,retry=True)
        self.assertEqual(resumed['progress']['held'],0)
        self.assertEqual(resumed['task']['pages'][0]['positions'][0],1)
    def test_large_legacy_cache(self):
        plan=self.fast_fixture(n=1)
        self.respond(plan,**{'1':'انتظر!'})
        upgraded=fast.step(self.path,reindex=True)
        self.assertEqual(upgraded['stage'],'text_done')
        self.assertEqual(upgraded['progress']['text_saved'],1)
    def test_large_rollback(self):
        import longbook
        from unittest.mock import patch
        plan=self.long_fixture()
        self.state=self.root/'.comic-turbo'/'book.json'
        def interrupt(*args,**kwargs):
            raise RuntimeError('simulated process interruption')
        with patch.object(longbook.adaptive,'update',interrupt):
            self.assertRaises(RuntimeError,self.respond,plan,**{'1':'أتذكرين المنارة القديمة؟'})
        self.assertEqual(fast.step(self.path),plan)
        self.assertFalse(longbook.read_saved(self.state))
    def test_large_terminal_review(self):
        self.long_fixture()
        for row in self.doc['inventory']:
            row['verified']=False
        turbo.put(self.path,self.doc)
        status=fast.step(self.path,status=True)
        self.assertEqual(status['stage'],'review')
        self.assertEqual(status['progress']['inventory_left'],100)
        self.assertEqual(status['progress']['text_pages_saved'],0)
    def test_large_classic_interop(self):
        self.long_fixture()
        state=self.root/'.comic-turbo'/'book.json'
        pending=turbo.restore(self.doc,state)
        request=turbo.batch(self.doc,pending,1)
        turbo.save(self.doc,state,pending,1,dict(batch=request['batch'],pages={'c01-p001':self.answers['c01-p001']}))
        self.assertEqual(fast.step(self.path)['progress']['text_saved'],12)
    def test_stream_interrupted(self):
        plan=self.long_fixture()
        reply={str(i+1):r for i,r in enumerate(self.answers['c01-p001'].values())}
        line=turbo.pack(dict(batch=plan['task']['batch'],ar=reply))+'\n'
        run=subprocess.run([sys.executable,str(ROOT/'fast.py'),str(self.path),'--stream'],
                           input=line.encode('utf-8'),capture_output=True)
        self.assertEqual(run.returncode,1,run.stderr)
        first,second=map(json.loads,run.stdout.splitlines())
        self.assertEqual(plan,first)
        self.assertEqual(fast.step(self.path)['task'],second['task'])
    def test_white_rim(self):
        im=balloon()
        alpha=letter.typeset(self.doc,self.root)[1]
        clean,_,_=compose.compose(self.root,self.doc,im,alpha)
        self.assertTrue(np.array_equal(np.asarray(clean),np.asarray(balloon(False))))
    def test_approvals_atomic(self):
        src=self.root/'images.cbz'
        with zipfile.ZipFile(src,'w') as z:
            for k in ['1','2']:
                z.writestr(k+'.png',data(balloon()))
        d=self.root/'book'
        self.cli('init',src,d,'--font',FONT)
        doc=turbo.read(d/'book.json')
        doc.update(cast=self.doc['cast'])
        for row,p in zip(doc['inventory'],doc['pages']):
            row.update(dict(self.row,id=p['id']))
            p['regions']=[self.r]
        turbo.put(d/'book.json',doc)
        self.cli('build',d)
        receipts={p['id']:turbo.read(d/'proofs'/p['id']/'receipt.json')['approval'] for p in doc['pages']}
        tokens=self.root/'reviewed.json'
        turbo.put(tokens,dict(receipts,p0002='stale'))
        self.cli('approve-set',d,tokens,status=2)
        self.assertFalse(any(r.get('approved') for r in turbo.read(d/'book.json')['inventory']))
        turbo.put(tokens,receipts)
        self.assertEqual(self.cli('approve-set',d,tokens)['approved_count'],2)
    def test_chapter(self):
        self.p['chapter']='one'
        row=copy.deepcopy(self.row)
        page=copy.deepcopy(self.p)
        row['id']=page['id']='second'
        page['regions'][0].pop('ar')
        page['chapter']='two'
        self.doc['pages'].append(page)
        self.doc['inventory'].append(row)
        pending=turbo.restore(self.doc,self.root)
        self.assertEqual(turbo.batch(self.doc,pending,10)['previous'],[])

    def test_local_patch_and_retry_limit(self):
        self.source(balloon())
        snap=self.snapshot()
        page=snap['pages'][0]
        base=self.root/'proofs/p0001'
        before=turbo.read(base/'receipt.json')
        self.row['approved']=before['approval']
        untouched={k:(self.root/k).stat().st_mtime_ns for k in before['files'] if k!=page['output']}
        dest=self.root/page['output']
        for attempt in range(3):
            with Image.open(dest) as im:
                arr=np.array(im)
            arr[1:4,2:5]=[0,0,0]
            Image.fromarray(arr).save(dest)
            status,path=compose.candidate(self.root,self.doc,'v')
            if attempt==2:
                self.assertEqual(status,'review')
                self.assertFalse(compose.receipt(self.root,self.doc,'v'))
                break
            self.assertEqual(status,'repaired',Path(path).read_text()[:200])
            self.assertEqual(turbo.read(Path(path))['pixels'],9)
            self.assertEqual(before,compose.receipt(self.root,self.doc,'v'))
            self.assertTrue(all((self.root/k).stat().st_mtime_ns==v for k,v in untouched.items()))
            self.assertEqual(compose.candidate(self.root,self.doc,'v')[0],'cached')
    def test_heal_missing_webp(self):
        self.source(balloon())
        self.doc['format']='webp'
        page=self.snapshot()['pages'][0]
        (self.root/page['output']).unlink()
        self.assertEqual(compose.candidate(self.root,self.doc,'v')[0],'repaired')
        self.assertTrue(compose.receipt(self.root,self.doc,'v'))
    def test_reletter_one(self):
        self.source(balloon())
        self.a.update(box=[150,110,290,221],minimum=13)
        self.row['regions'].append('s')
        self.row['anchors']['s']=dict(self.a,box=[305,110,465,221])
        self.p['regions'].append(dict(id='s',src='Wait!',ar='انتظر!'))
        im=balloon(False)
        for x,s in [(222,'Hello!'),(380,'Wait!')]:
            ImageDraw.Draw(im).text((x,170),s,anchor='mm',font=ImageFont.truetype(FONT,30),fill='black')
        self.source(im)
        old=self.snapshot()['pages'][0]
        with Image.open(self.root/old['output']) as img:
            before=np.array(img)
        self.r['ar']='أهلًا!'
        new=self.snapshot()['pages'][0]
        draw=turbo.read(self.root/'proofs/p0001/draw.json')
        self.assertEqual(draw['reused_regions'],['s'])
        with Image.open(self.root/new['output']) as img:
            after=np.array(img)
        self.assertTrue(np.array_equal(before[:,300:],after[:,300:]))
        self.assertFalse(np.array_equal(before,after))
    def test_title_source_color(self):
        self.art_setup()
        self.a.update(kind='title',ink_color='source')
        im=self.base.copy()
        im[self.mask]=[240,196,45]
        self.source(Image.fromarray(im))
        self.assertEqual(self.snapshot()['pages'][0]['print_colors']['r'],'#f0c42d')
    def test_cluster_cleanup(self):
        import art_repair
        self.art_setup()
        base=self.base.copy()
        base[:,187:]=[105,130,70]
        old=base.copy()
        old[self.mask]=250
        guard=np.zeros_like(self.mask)
        guard[96:99,83:440]=True
        clean=art_repair.smooth(old,self.mask,guard,[('a',self.a['zone'])])
        self.assertLessEqual(np.abs(clean.astype(int)-base).max(),1)
        self.assertTrue(np.array_equal(clean[~self.mask],old[~self.mask]))
    def test_reflow_without_shrinking(self):
        import layout
        item=dict(box=[0,0,120,60],minimum=23,maximum=23,shape='inscribed',gap=8,text='أين المفتاح؟',id='one')
        if Path(FONT).name!='DejaVuSans-Bold.ttf':
            self.skipTest('Exact font geometry fixture')
        plan=layout.plan(dict(items=[item],font_file=FONT),self.root)['planned'][0]
        self.assertEqual((plan['repair'],plan['font_px']),('reflow_gap_2',23))
        self.assertFalse(layout.overlap(*plan['boxes']))
    def test_all_modes(self):
        import adaptive
        self.long_fixture()
        for mode,cap in [('auto',12),('quality',12),('turbo',48),('ultra-turbo',144),('ultra',144),('lite',4)]:
            task=fast.step(self.path,profile=mode)
            self.assertEqual(task['controller']['line_limit'],cap)
            self.assertEqual(adaptive.current(self.root/'.comic-turbo'/'book.json'),mode)
            self.assertEqual(task['task'],fast.step(self.path)['task'])
            self.assertIn('@'+task['task']['batch'],adaptive.wire(task['task']))
    def test_story_timeline_and_term(self):
        import story
        self.long_fixture()
        first,second=[p['id'] for p in self.doc['pages'][:2]]
        story.merge(self.doc,[dict(id='pier',kind='place',aliases=['lighthouse'],text='المنارة'),
                              dict(id='later',kind='event',text='وصلت السفينة',**{'from':second})])
        turbo.put(self.path,self.doc)
        plan=fast.step(self.path)
        self.assertNotIn('وصلت السفينة',str(plan['task']))
        result=self.respond(plan,**{'1':'أتذكرين البيت؟'})
        self.assertIn('story_term',result['task']['repair']['1']['codes'])
        self.assertIn('وصلت السفينة',str(fast.step(self.path,profile='ultra')['task']['memory']))
    def test_correction_roles(self):
        import story
        self.fast_fixture(1)
        story.merge(self.doc,[dict(id='p',kind='correction',speaker='may',addressee='peter',
                     source='You must wait!',bad='توقف!',text='انتظر!')])
        turbo.put(self.path,self.doc)
        plan=fast.step(self.path)
        bad=self.respond(plan,**{'1':'توقف!'})
        self.assertIn('known_bad_translation',bad['task']['repair']['1']['codes'])
        self.assertEqual(self.respond(bad,**{'1':'انتظر!'})['stage'],'text_done')
        self.assertFalse(story.matches(self.doc['story']['p'],dict(self.p['regions'][0],addressee='ali'),self.row))
    def test_learn_retry(self):
        self.fast_fixture(1,fast_pages=1)
        for k in ('pages','inventory'):
            self.doc[k].append(dict(self.doc[k][0],id='p0002'))
        turbo.put(self.path,self.doc)
        a=self.respond(fast.step(self.path),**{'1':'انتظري!'})
        b=self.respond(a,**{'1':'انتظر!'})
        self.assertEqual(b['task']['examples']['1']['ar'],'انتظر!')
    def test_reader_without_external(self):
        import comic_ocr
        from unittest.mock import patch
        if not len(comic_ocr.templates()):
            self.skipTest('No local Latin font available')
        for angle in (0,16):
            im=Image.new('L',(360,150),255)
            ImageDraw.Draw(im).text((180,75),'DANGER',anchor='mm',fill=0,font=ImageFont.truetype(book.default_font(),40))
            im=im.rotate(angle,fillcolor=255)
            with patch('shutil.which',return_value=None):
                d=comic_ocr.extract(im,None)
            self.assertIn('DANGER',[r['text'] for r in d['alternates']])
    def test_worker_and_gpu_fallback(self):
        import adaptive,comic_ocr
        from unittest.mock import patch
        with patch.dict(sys.modules,{'cupy':None}):
            planes,device=comic_ocr.planes(np.array([[40,240]]),True)
        self.assertEqual(device,'cpu')
        self.assertEqual(planes[0].tolist(),[[True,False]])
        self.assertEqual(adaptive.workers(self.doc,[0]*9,'build','lite',None),1)
    def test_prefetch_consume_story(self):
        source=self.root/'test.cbz'
        with zipfile.ZipFile(source,'w') as z:
            z.writestr('1.png',data(balloon()))
        d=self.root/'work'
        self.cli('init',source,d,'--font',FONT)
        f=self.root/'notes.json'
        turbo.put(f,[dict(id='v',kind='voice',text='مقتضب')])
        self.assertEqual(self.cli('story',d,f)['records'],1)
        self.cli('prefetch',d)
        self.assertFalse((d/'ocr/p0001.json').exists())
        self.assertEqual(self.cli('prepare',d)['cached'],1)
        self.assertTrue((d/'ocr/p0001.json').is_file())


if __name__=='__main__':
    if '--font' in sys.argv:
        i=sys.argv.index('--font')
        FONT=sys.argv[i+1]
        del sys.argv[i:i+2]
    if not FONT:
        sys.exit('Specify --font path/to/arabic.ttf')
    unittest.main(verbosity=2)
