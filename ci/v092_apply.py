from pathlib import Path
import sys,re
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
bot=root/"comicbot/src/main/java/dev/comictranslate/bot/android"
def edit(path,pairs):
    s=path.read_text()
    for old,new in pairs:
        assert s.count(old)==1, (str(path),old[:100],s.count(old))
        s=s.replace(old,new)
    path.write_text(s)

# A closed, eroded mask: fill only holes completely enclosed by this component.
# Never bridge open gaps between disjoint row segments.
(app/"ClosedBalloonMask.kt").write_text("""package dev.comictranslate.cr

internal object ClosedBalloonMask {
    fun interior(owned:BooleanArray,w:Int,h:Int):BooleanArray {
        require(w>0 && h>0 && owned.size==w*h)
        val outside=BooleanArray(owned.size)
        val queue=IntArray(owned.size)
        var read=0;var write=0
        fun add(x:Int,y:Int) {
            if(x !in 0 until w || y !in 0 until h)return
            val i=y*w+x
            if(!owned[i] && !outside[i]) {outside[i]=true;queue[write++]=i}
        }
        for(x in 0 until w){add(x,0);add(x,h-1)}
        for(y in 0 until h){add(0,y);add(w-1,y)}
        while(read<write) {
            val i=queue[read++];val x=i%w;val y=i/w
            add(x-1,y);add(x+1,y);add(x,y-1);add(x,y+1)
            add(x-1,y-1);add(x+1,y-1);add(x-1,y+1);add(x+1,y+1)
        }
        val safe=BooleanArray(owned.size)
        for(y in 1 until h-1)for(x in 1 until w-1) {
            var inside=true
            for(dy in -1..1)for(dx in -1..1)
                if(outside[(y+dy)*w+x+dx])inside=false
            safe[y*w+x]=inside
        }
        return safe
    }
    // Largest all-inside rectangle, O(w*h), no sampling or skipped rows.
    fun rectangle(mask:BooleanArray,w:Int,h:Int,minW:Int,minH:Int):IntArray? {
        val heights=IntArray(w);val stack=IntArray(w+1)
        var best:IntArray?=null;var area=0L
        for(y in 0 until h) {
            for(x in 0 until w)heights[x]=if(mask[y*w+x])heights[x]+1 else 0
            var top=0
            for(x in 0..w) {
                val current=if(x==w)0 else heights[x]
                while(top>0 && heights[stack[top-1]]>current) {
                    val height=heights[stack[--top]]
                    val left=if(top==0)0 else stack[top-1]+1
                    val width=x-left
                    val score=width.toLong()*height
                    if(width>=minW && height>=minH && score>area) {
                        area=score;best=intArrayOf(left,y-height+1,x,y+1)
                    }
                }
                if(x<w)stack[top++]=x
            }
        }
        return best
    }
}
""")
p=app/"BalloonMaskDetector.kt"
edit(p,[
("1450f / max(width, height)","2200f / max(width, height)"),
("brightness>=158 && chroma<=111","brightness>=182 && chroma<=52"),
("bw in 18..(w*.53f).toInt()","bw in 10..(w*.60f).toInt()"),
("bh in 15..(h*.24f).toInt() && component.area>=85","bh in 8..(h*.28f).toInt() && component.area>=45"),
("density>=.16f && bw.toFloat()/bh in .40f..8.5f","density>=.24f && bw.toFloat()/bh in .35f..9.0f"),
("val best=votes.maxByOrNull {it.value} ?: return null","val best=votes.filterKeys { id -> bubbles.any {it.id==id} }.maxByOrNull {it.value} ?: return null"),
("if(best.value<max(9,samples/7))return null","if(best.value<max(12,samples/5))return null"),
("private val rows = HashMap<Int, Array<IntArray>>()","private data class Mask(val x:Int,val y:Int,val w:Int,val h:Int,val safe:BooleanArray)\n    private val masks=HashMap<Int,Mask>()"),
])
s=p.read_text()
start=s.index("    /** Per-row foreground span")
end=s.index("    /** Background reference",start)
s=s[:start]+"""    private fun mask(bubble:Bubble):Mask=masks.getOrPut(bubble.id) {
        val b=bubble.bounds
        val left=((b.left*scale).toInt()-2).coerceAtLeast(0)
        val top=((b.top*scale).toInt()-2).coerceAtLeast(0)
        val right=((b.right*scale).toInt()+3).coerceAtMost(w)
        val bottom=((b.bottom*scale).toInt()+3).coerceAtMost(h)
        val mw=right-left;val mh=bottom-top
        val owned=BooleanArray(mw*mh) {i -> labels[(top+i/mw)*w+left+i%mw]==bubble.id}
        Mask(left,top,mw,mh,ClosedBalloonMask.interior(owned,mw,mh))
    }
    fun contains(bubble:Bubble,x:Int,y:Int):Boolean {
        val m=mask(bubble)
        val xx=(x*scale).toInt()-m.x;val yy=(y*scale).toInt()-m.y
        return xx in 0 until m.w && yy in 0 until m.h && m.safe[yy*m.w+xx]
    }
    fun textArea(bubble:Bubble):Rect? {
        val m=mask(bubble)
        val rect=ClosedBalloonMask.rectangle(m.safe,m.w,m.h,
            max(8,(25*scale).toInt()),max(7,(20*scale).toInt())) ?: return null
        val left=kotlin.math.ceil((m.x+rect[0])/scale).toInt()+2
        val top=kotlin.math.ceil((m.y+rect[1])/scale).toInt()+2
        val right=((m.x+rect[2])/scale).toInt()-2
        val bottom=((m.y+rect[3])/scale).toInt()-2
        if(right-left<20 || bottom-top<16)return null
        // Verify every original pixel before allowing any drawing.
        for(y in top until bottom)for(x in left until right)
            if(!contains(bubble,x,y))return null
        return Rect(left,top,right,bottom)
    }

"""+s[end:]
p.write_text(s)
# Keep the original if OCR or layout cannot be safely placed.
p=app/"BubbleTextRenderer.kt"
edit(p,[
("if(text.isBlank() || text.none", "if(item.ocrReviewReason.isNotBlank() || text.isBlank() || text.none"),
("val layout=typeset(text,area.width(),area.height())","val layout=typeset(text,area.width(),area.height(),max(source.width,source.height))"),
("private fun typeset(text:String,width:Int,height:Int):StaticLayout?","private fun typeset(text:String,width:Int,height:Int,pageSize:Int):StaticLayout?"),
("if(width<25 || height<20)return null","if(width<20 || height<16)return null"),
("var size=min(38f,max(13f,height*.42f))","var size=min(pageSize*.026f,max(13f,height*.52f))"),
("while(size>=9f)","while(size>=max(9f,pageSize*.006f))"),
("if(lay.height<=height && lay.lineCount<=16)return lay","if(lay.height<=height && lay.lineCount<=16 && (0 until lay.lineCount).all { lay.getLineWidth(it)<=width })return lay"),
])
s=p.read_text()
start=s.index("            // Preserve the source image")
end=s.index("            val save=canvas.save()",start)
s=s[:start]+"""            // Only erase dark OCR ink inside the verified mask. Never repaint
            // a full row or the area between disconnected bright components.
            val ink=if(item.ocrInkBounds.isEmpty())listOf(item.bounds) else item.ocrInkBounds
            val patches=ArrayList<Triple<Rect,IntArray,Int>>()
            var unsafe=false
            for(line in ink) {
                val box=Rect(line)
                val margin=max(2,(line.height()*.12f).toInt())
                box.inset(-margin,-margin)
                if(!box.intersect(0,0,source.width,source.height)) {unsafe=true;break}
                val pixels=IntArray(box.width()*box.height())
                source.getPixels(pixels,0,box.width(),box.left,box.top,box.width(),box.height())
                val light=ArrayList<Int>()
                for(i in pixels.indices) {
                    val x=box.left+i%box.width();val y=box.top+i/box.width()
                    val c=pixels[i]
                    val r=Color.red(c);val g=Color.green(c);val b=Color.blue(c)
                    if(detector.contains(bubble,x,y) && minOf(r,g,b)>=182 &&
                        maxOf(r,g,b)-minOf(r,g,b)<=52)light.add(c)
                }
                if(light.size<max(5,pixels.size/12)) {unsafe=true;break}
                val fill=Color.rgb(light.map{Color.red(it)}.sorted()[light.size/2],
                    light.map{Color.green(it)}.sorted()[light.size/2],
                    light.map{Color.blue(it)}.sorted()[light.size/2])
                var count=0;var outsideInk=0
                for(i in pixels.indices) {
                    val c=pixels[i];val r=Color.red(c);val g=Color.green(c);val b=Color.blue(c)
                    val x=box.left+i%box.width();val y=box.top+i/box.width()
                    if(minOf(r,g,b)<210 && maxOf(r,g,b)-minOf(r,g,b)<=52) {
                        if(detector.contains(bubble,x,y)) {pixels[i]=fill;count++}
                        else if(line.contains(x,y))outsideInk++
                    }
                }
                if(count==0 || outsideInk>max(2,count/16)) {unsafe=true;break}
                patches.add(Triple(box,pixels,count))
            }
            if(unsafe || patches.isEmpty()) {skipped++;continue}
            for((box,pixels,_) in patches)
                out.setPixels(pixels,0,box.width(),box.left,box.top,box.width(),box.height())
"""+s[end:]
# Avoid overlapping patches restoring original glyphs: apply only changed safe pixels.
s=s.replace("out.setPixels(pixels,0,box.width(),box.left,box.top,box.width(),box.height())","for(i in pixels.indices) {\\n                    val x=box.left+i%box.width();val y=box.top+i/box.width()\\n                    if(pixels[i]!=source.getPixel(x,y))out.setPixel(x,y,pixels[i])\\n                }".replace("\\n","\n"))
p.write_text(s)
edit(bot/"ComicPageAnalyzer.kt",[('val ocrReviewReason: String = ""','val ocrReviewReason: String = "",\n    val ocrInkBounds: List<Rect> = emptyList()')])
p=app/"ResilientPageTranslator.kt"
edit(p,[
("s.count {it in 'A'..'Z' || it in 'a'..'z'}>=2","s.count {it in 'A'..'Z' || it in 'a'..'z'}>=2 || s.trim().trimEnd('!','?','.').uppercase() in setOf(\"I\",\"A\")"),
("it.id !in covered && it.bounds.width()>=32 &&\n                it.bounds.height()>=22 && it.density>=.19f &&\n                it.pixelCount>=250 && detector.textLikelihood(it)>.018f","it.id in covered || (it.bounds.width()>=18 &&\n                it.bounds.height()>=14 && it.density>=.24f &&\n                it.pixelCount>=45 && detector.textLikelihood(it)>.018f)"),
("}.sortedBy {abs(detector.textLikelihood(it)-.075f)}.take(18)","}.sortedWith(compareBy<BalloonMaskDetector.Bubble> {it.id !in covered}.thenBy {abs(detector.textLikelihood(it)-.075f)})"),
("for(bubble in missed) {","for(bubble in missed.take(80)) {"),
("val parts=Tasks.await(ocr.recognize(crop))","val factor=(1100f/maxOf(crop.width,crop.height)).coerceIn(1f,4f)\n                    val large=if(factor>1.1f)Bitmap.createScaledBitmap(crop,\n                        (crop.width*factor).toInt(),(crop.height*factor).toInt(),true) else crop\n                    val sx=large.width.toFloat()/crop.width;val sy=large.height.toFloat()/crop.height\n                    val parts=try {Tasks.await(ocr.recognize(large))} finally {if(large!==crop)large.recycle()}"),
("val absolute=Rect(p.boundingBox)","val absolute=Rect((p.boundingBox.left/sx).toInt(),(p.boundingBox.top/sy).toInt(),\n                            kotlin.math.ceil(p.boundingBox.right/sx).toInt(),kotlin.math.ceil(p.boundingBox.bottom/sy).toInt())"),
("val dialogue=ArrayList<OcrRegion>()","val dialogue=ArrayList<OcrRegion>()\n        val inkBounds=HashMap<Rect,List<Rect>>()"),
("val geometric=overlapRatio(prev.boundingBox,r.boundingBox)>.28f","val geometric=overlapRatio(prev.boundingBox,r.boundingBox)>.55f"),
("val text=filtered.joinToString(\" \") {normalized(it.english)}","filtered.sortWith(compareBy<OcrRegion>{it.boundingBox.centerY()}.thenBy{it.boundingBox.left})\n            inkBounds[Rect(left,top,right,bottom)]=filtered.map {Rect(it.boundingBox)}\n            val text=filtered.joinToString(\" \") {normalized(it.english)}"),
("region.sourceLineCount,region.confidence,region.reviewReason))","region.sourceLineCount,region.confidence,region.reviewReason,inkBounds[region.boundingBox].orEmpty()))"),
("if(dialogue.isEmpty() && missed.isNotEmpty()) {","val unresolved=missed.count {it.id !in grouped}\n        unmatched+=unresolved\n        if(dialogue.isEmpty() && (missed.isNotEmpty() || unmatched>0)) {"),
])
# fix original tiled coordinate mismatch when resizing is skipped
edit(bot/"EnglishPageOcr.kt",[
("result.addAll(toReadings(words,scale,.69f,left,top))","result.addAll(toReadings(words,if(resized===originalTile)1f else scale,.69f,left,top))"),
("originalTile.recycle()","if(originalTile!==bitmap)originalTile.recycle()"),
])
p=app/"ComicTranslateService.kt"
edit(p,[
("if(result.failed>0)throw IllegalStateException(","if(result.failed>0 || result.unassignedEnglish>0)throw IllegalStateException("),
("result.failed==0\n                                    // A PNG","result.failed==0 && result.unassignedEnglish==0\n                                    // A PNG"),
('" من "+result.detected+" فقاعة. المحرك سيعيد المحاولة لاحقًا"','" من "+result.detected+" فقاعة؛ نصوص غير محسومة: "+result.unassignedEnglish'),
])
s=p.read_text().replace("translated_v05/","translated_v092/").replace("-v091","-v092")
start=s.index("            return remaining.any {now ->")
end=s.index("        } catch(_:Exception)",start)
s=s[:start]+"""            // Any surviving OCR text overlapping an original line blocks a
            // complete marker, including short dialogue such as YES or HERE.
            return remaining.any {now ->
                val text=now.english.filter {it in 'A'..'Z' || it in 'a'..'z'}
                text.length>=2 && original.any {old ->
                    val regions=old.ocrInkBounds.ifEmpty {listOf(old.bounds)}
                    regions.any {box ->
                        val overlap=Rect(box)
                        overlap.intersect(now.boundingBox) &&
                            overlap.width().toLong()*overlap.height() >=
                            minOf(box.width().toLong()*box.height(),
                                now.boundingBox.width().toLong()*now.boundingBox.height())*.20
                    }
                }
            }
"""+s[end:]
p.write_text(s)
p=app/"ComicReaderActivity.kt"
edit(p,[
('"الصفحة معربة وجاهزة؛ اضغط ترجمة"','if(doneFor(index).readTextOrEmpty()=="translated-v092")"الصفحة معربة وجاهزة" else "ترجمة جزئية؛ اضغط مطولًا لإعادة الترجمة"'),
('status.text="الترجمة داخل الفقاعات · اضغط الأصل للعودة"','status.text=if(doneFor(page).readTextOrEmpty()=="translated-v092")"الترجمة داخل الفقاعات · اضغط الأصل للعودة" else "ترجمة جزئية؛ اضغط مطولًا لإعادة الترجمة"'),
('setOnClickListener{toggleArabic()}','setOnClickListener{toggleArabic()}\n            setOnLongClickListener {if(!processing)startTranslation();true}'),
('listOf("finished","paused","failed")','listOf("finished","paused","failed","partial")'),
])
s=p.read_text().replace("translated_v05/","translated_v092/")
s=s.replace('private fun doneFor(index:Int):File = File(folder,"done-"+index+".txt")','private fun doneFor(index:Int):File = File(folder,"done-"+index+".txt")\n    private fun File.readTextOrEmpty():String=try {readText().trim()}catch(_:Exception){""}')
p.write_text(s)
# Synthetic mask regression: open notch must remain outside; enclosed text hole
# can be erased, and rectangle never crosses gaps.
test=root/"app/src/test/java/dev/comictranslate/cr/ClosedBalloonMaskTest.kt"
test.parent.mkdir(parents=True,exist_ok=True)
test.write_text("""package dev.comictranslate.cr
import org.junit.Test
import org.junit.Assert.*
class ClosedBalloonMaskTest {
    @Test fun openNotchAndEnclosedInk() {
        val w=15;val h=15
        val m=BooleanArray(w*h){i -> i%w in 1..13 && i/w in 1..13}
        m[7*w+4]=false
        for(x in 9..14) m[7*w+x]=false
        val safe=ClosedBalloonMask.interior(m,w,h)
        assertTrue(safe[7*w+4])
        assertFalse(safe[7*w+10])
        assertFalse(safe[7*w+8])
        val r=ClosedBalloonMask.rectangle(safe,w,h,3,3)!!
        for(y in r[1] until r[3])for(x in r[0] until r[2])assertTrue(safe[y*w+x])
    }
    @Test fun emptyMaskDoesNotPaint() {
        val safe=ClosedBalloonMask.interior(BooleanArray(100),10,10)
        assertNull(ClosedBalloonMask.rectangle(safe,10,10,2,2))
    }
}
""")
# Update versionName without modifying applicationId or signing.
gradle=root/"app/build.gradle.kts"
if gradle.exists():
    s=gradle.read_text()
    s=re.sub(r'versionName\s*=\s*"[^"]+"','versionName = "0.9.2"',s)
    gradle.write_text(s)
print("CR 0.9.2: verified mask, OCR rescan, partial accounting, new cache")
