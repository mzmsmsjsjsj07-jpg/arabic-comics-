from pathlib import Path
import re,sys
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
def edit(p,pairs):
    s=p.read_text()
    for old,new in pairs:
        assert s.count(old)==1,(p.name,old[:100],s.count(old))
        s=s.replace(old,new)
    p.write_text(s)

# Candidate association uses the closed interior, not just bright pixel votes.
# Dense bold text may obscure the bright background; test nearby candidates.
p=app/"BalloonMaskDetector.kt"
s=p.read_text()
a=s.index("        val best=votes.filterKeys")
z=s.index("    /** Tiny dark neutral",a)
s=s[:a]+"""        val ranked=bubbles.mapNotNull {b ->
            val overlap=Rect(b.bounds)
            if(!overlap.intersect(r))return@mapNotNull null
            val fraction=overlap.width().toLong()*overlap.height().toFloat()/
                (r.width().toLong()*r.height()).coerceAtLeast(1L)
            if(fraction<.78f)return@mapNotNull null
            if(!b.bounds.contains(r.centerX(),r.centerY()))return@mapNotNull null
            var owned=0
            for(iy in 0..8)for(ix in 0..8) {
                val x=r.left+(r.width()-1)*ix/8
                val y=r.top+(r.height()-1)*iy/8
                if(contains(b,x,y))owned++
            }
            if(owned<47 || !contains(b,r.centerX(),r.centerY()))return@mapNotNull null
            b to (owned+(votes[b.id]?:0)*.35f)
        }.sortedByDescending {it.second}
        val best=ranked.firstOrNull() ?: return null
        if(ranked.size>1 && best.second-ranked[1].second<6f)return null
        return best.first
    }

"""+s[z:]
p.write_text(s)
edit(p,[
("fun textArea(bubble:Bubble):Rect? {","fun textArea(bubble:Bubble,aspect:Float=0f):Rect? {"),
("max(8,(25*scale).toInt()),max(7,(20*scale).toInt()))","max(5,(14*scale).toInt()),max(5,(14*scale).toInt()),aspect)"),
("if(right-left<20 || bottom-top<16)return null","if(right-left<12 || bottom-top<12)return null"),
])
# Median background color sampled exclusively from the component's bright
# original pixels. Reject highly variable backgrounds rather than paint art.
s=p.read_text()
a=s.index("    /** Background reference")
s=s[:a]+"""    fun background(bubble:Bubble):Int? {
        val m=mask(bubble)
        val colors=ArrayList<Int>()
        val stride=max(1,kotlin.math.sqrt((m.w*m.h/1800f).toDouble()).toInt())
        for(y in 0 until m.h step stride)for(x in 0 until m.w step stride) {
            if(!m.safe[y*m.w+x])continue
            val i=(m.y+y)*w+m.x+x
            if(labels[i]==bubble.id)colors.add(colorPixels[i])
        }
        if(colors.size<12)return null
        fun median(values:List<Int>)=values.sorted()[values.size/2]
        val r=median(colors.map{(it ushr 16) and 255})
        val g=median(colors.map{(it ushr 8) and 255})
        val b=median(colors.map{it and 255})
        val consistent=colors.count {c ->
            maxOf(kotlin.math.abs(((c ushr 16) and 255)-r),
                kotlin.math.abs(((c ushr 8) and 255)-g),kotlin.math.abs((c and 255)-b))<=30
        }
        if(consistent<colors.size*.70f)return null
        return android.graphics.Color.rgb(r,g,b)
    }
}
"""
p.write_text(s)
edit(app/"ClosedBalloonMask.kt",[
("minW:Int,minH:Int):IntArray?","minW:Int,minH:Int,aspect:Float=0f):IntArray?"),
("val score=width.toLong()*height\n                    if(width>=minW && height>=minH && score>area) {\n                        area=score;best=intArrayOf(left,y-height+1,x,y+1)","""val fw=if(aspect>0f)minOf(width,(height*aspect).toInt()) else width
                    val fh=if(aspect>0f)minOf(height,(width/aspect).toInt()) else height
                    val score=fw.toLong()*fh
                    if(fw>=minW && fh>=minH && score>area) {
                        val l=left+(width-fw)/2
                        val t=y-height+1+(height-fh)/2
                        area=score;best=intArrayOf(l,t,l+fw,t+fh)""")
])
p=app/"BubbleTextRenderer.kt"
edit(p,[
("val skipped: Int)","val skipped: Int,val reasons:Map<String,Int> = emptyMap())"),
("        var skipped=0","""        var skipped=0
        val reasons=linkedMapOf<String,Int>()
        fun skip(reason:String) {skipped++;reasons[reason]=(reasons[reason]?:0)+1}"""),
("                skipped++;continue","                skip(\"قراءة أو ترجمة غير صالحة\");continue"),
("if(bubble==null || bubble.id in used) {skipped++;continue}","if(bubble==null || bubble.id in used) {skip(\"حدود غير محسومة\");continue}"),
("""            val area=detector.textArea(bubble)
            if(area==null || area.width()<25 || area.height()<20) {skipped++;continue}
            val layout=typeset(text,area.width(),area.height(),max(source.width,source.height))
            if(layout==null) {skipped++;continue}""","""            val fit=listOf(0f,.65f,1f,1.4f,2f,3f).mapNotNull {ratio ->
                val area=detector.textArea(bubble,ratio) ?:return@mapNotNull null
                val lay=typeset(text,area.width(),area.height(),max(source.width,source.height))
                    ?:return@mapNotNull null
                area to lay
            }.maxByOrNull {it.second.paint.textSize}
            if(fit==null) {skip("مساحة الكتابة لا تكفي");continue}
            val (area,layout)=fit
            val background=detector.background(bubble)
            if(background==null) {skip("خلفية غير متجانسة");continue}"""),
("if(unsafe || patches.isEmpty()) {skipped++;continue}","if(unsafe || patches.isEmpty()) {skip(\"تعذر تنظيف الحروف بأمان\");continue}"),
("return Result(out,painted,skipped)","return Result(out,painted,skipped,reasons)"),
("if(width<20 || height<16)return null","if(width<12 || height<12)return null"),
("while(size>=max(9f,pageSize*.006f))","while(size>=max(7f,pageSize*.0045f))"),
('typeface=Typeface.create("sans-serif",Typeface.BOLD)','typeface=Typeface.create("sans-serif",Typeface.NORMAL)'),
])
s=p.read_text()
a=s.index("                val light=ArrayList<Int>()")
z=s.index("                patches.add(",a)
s=s[:a]+"""                // Use the whole verified balloon when bold letters occupy
                // almost all of a line. Retain pale background pixels.
                fun lum(c:Int)=(Color.red(c)*30+Color.green(c)*59+Color.blue(c)*11)/100
                val reference=lum(background)
                var count=0;var outsideInk=0
                for(i in pixels.indices) {
                    val c=pixels[i]
                    val x=box.left+i%box.width();val y=box.top+i/box.width()
                    val contrast=reference-lum(c)
                    if(contrast>=12 && detector.contains(bubble,x,y)) {
                        pixels[i]=background;count++
                    } else if(contrast>=55 && line.contains(x,y) &&
                        !detector.contains(bubble,x,y))outsideInk++
                }
                if(count==0 || outsideInk>max(8,count/3)) {unsafe=true;break}
"""+s[z:]
# Never modify pixels outside the closed mask, including overlapping patches.
s=s.replace("if(pixels[i]!=source.getPixel(x,y))out.setPixel(x,y,pixels[i])",
    "if(detector.contains(bubble,x,y) && pixels[i]!=source.getPixel(x,y))out.setPixel(x,y,pixels[i])")
p.write_text(s)

# Reduce false duplicate line readings and do not drop recognized words
# merely because Baberu returned a shorter fluent sentence.
p=app/"ResilientPageTranslator.kt"
edit(p,[
("it.bounds.height()>=14 && it.density>=.24f","it.bounds.height()>=14 && it.density>=.18f"),
("val geometric=overlapRatio(prev.boundingBox,r.boundingBox)>.55f","val geometric=overlapRatio(prev.boundingBox,r.boundingBox)>.55f &&\n                        abs(prev.boundingBox.centerY()-r.boundingBox.centerY())<=maxOf(2,minOf(prev.boundingBox.height(),r.boundingBox.height())/2)"),
("if(compact.length>compactEnglish(filtered[repeated].english).length)","if(r.confidence>filtered[repeated].confidence+.10f ||\n                        (compact.length>compactEnglish(filtered[repeated].english).length &&\n                        r.confidence>=filtered[repeated].confidence-.10f))"),
("return if(words.isEmpty() || shared.toFloat()/words.size>=.6f)whole else lines","return if(words.isNotEmpty() && shared==words.size && b.length>=a.length)whole else lines"),
])
# Provide precise failure causes; a partial page is not a crashed page.
p=app/"ComicTranslateService.kt"
edit(p,[
('var lastError=""','var lastError=""\n        var pageDetail=""'),
('val target=translatedFile(book,i)','val target=translatedFile(book,i)\n                pageDetail=""'),
('if(result.detected==0) {','''pageDetail="صفحة "+(i+1)+": قراءة "+result.detected+
                                "، ترجمة "+result.translated+"، غير محسوم "+result.unassignedEnglish
                            if(result.detected==0) {'''),
('if(picture.painted==0) {','''pageDetail+="، رسم "+picture.painted+"، مرفوض "+picture.skipped+
                                        (if(picture.reasons.isEmpty())"" else " · "+
                                        picture.reasons.entries.joinToString("، "){it.key+": "+it.value})
                                    if(picture.painted==0) {'''),
('partialPages++\n                                        errors++','partialPages++'),
('lastError="صفحة "+(i+1)+": "+reason','lastError="صفحة "+(i+1)+": "+reason\n                    pageDetail=(pageDetail+" · "+lastError).trim()'),
('" · معربة: "+painted+" · أخطاء: "+errors','" · كاملة: "+painted+" · جزئية: "+partialPages+" · فاشلة: "+errors+\n                    (if(pageDetail.isBlank())"" else "\\n"+pageDetail.take(220))'),
('painted==0 && errors>0 -> "failed"','painted==0 && partialPages==0 && errors>0 -> "failed"'),
('painted==0 && errors>0 -> "فشل تعريب الصفحات. "+lastError+','result=="failed" -> "فشل تعريب الصفحات. "+lastError+'),
('painted==0 -> "لم يعثر OCR','painted==0 && partialPages==0 -> "لم يعثر OCR'),
])
# Reuse a single OCR instance to avoid allocating a second Paddle model on
# every completed page.
p=app/"ResilientPageTranslator.kt"
edit(p,[("    override fun close()=ocr.close()","    fun verifyPage(bitmap:Bitmap):List<OcrRegion> = ocr.pageEvidence(bitmap)\n\n    override fun close()=ocr.close()")])
p=app/"ComicTranslateService.kt"
edit(p,[
("picture.bitmap,result.candidates)","picture.bitmap,result.candidates,analyzer)"),
("private fun hasResidualEnglish(bitmap:Bitmap,original:List<PageCandidate>):Boolean {\n        val verifier=EnglishPageOcr(applicationContext)","private fun hasResidualEnglish(bitmap:Bitmap,original:List<PageCandidate>,analyzer:ResilientPageTranslator):Boolean {"),
("val remaining=Tasks.await(verifier.recognize(bitmap))","val remaining=analyzer.verifyPage(bitmap)"),
("} finally {verifier.close()}","}"),
])
for n in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/n
    p.write_text(p.read_text().replace("v097","v098"))

test=root/"app/src/test/java/dev/comictranslate/cr/MaskLayoutRegressionTest.kt"
test.parent.mkdir(parents=True,exist_ok=True)
test.write_text("""package dev.comictranslate.cr
import org.junit.Test
import org.junit.Assert.*
class MaskLayoutRegressionTest {
    @Test fun layoutAlternativesNeverCrossOpenNotch() {
        val w=40;val h=30
        val m=BooleanArray(w*h){i -> i%w in 2..37 && i/w in 2..27}
        for(y in 0..15)for(x in 15..25)m[y*w+x]=false
        val safe=ClosedBalloonMask.interior(m,w,h)
        for(aspect in listOf(0f,.65f,1f,1.4f,2f,3f)) {
            val r=ClosedBalloonMask.rectangle(safe,w,h,4,4,aspect)
            assertNotNull(r)
            for(y in r!![1] until r[3])for(x in r[0] until r[2])assertTrue(safe[y*w+x])
        }
    }
}
""")
g=root/"app/build.gradle.kts"
s=g.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>15',s);assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.8"',s);assert n==1
g.write_text(s)
print("CR 0.9.8: component background fallback, mask-safe layout, page diagnostics and shared OCR")
