from pathlib import Path
import sys,re
root=Path(sys.argv[1])
app=root/"app/src/main/java/dev/comictranslate/cr"
bot=root/"comicbot/src/main/java/dev/comictranslate/bot/android"
def edit(p,changes):
    s=p.read_text()
    for old,new in changes:
        assert s.count(old)==1,(p.name,old[:100],s.count(old))
        s=s.replace(old,new)
    p.write_text(s)

# Use raw ML Kit line results, not the cross-engine review gate for multiple
# variants of the same ML Kit recognizer. Preserve coordinates and reading pass.
edit(bot/"EnglishPageOcr.kt",[
('    val reviewReason:String=""','    val reviewReason:String="",\n    val readingPass:Int=0'),
('    private fun compact(s:String)', '''    private fun asRegions(items:List<HybridOcrReading>,bitmap:Bitmap,pass:Int):List<OcrRegion> =
        items.map { r ->
            OcrRegion(r.text,Rect(r.box.left.coerceIn(0,bitmap.width),
                r.box.top.coerceIn(0,bitmap.height),r.box.right.coerceIn(0,bitmap.width),
                r.box.bottom.coerceIn(0,bitmap.height)),r.lineCount,r.confidence,"",pass)
        }.filter {it.boundingBox.width()>2 && it.boundingBox.height()>2}

    /** Independent original, contrast and tile evidence, no fusion veto. */
    fun pageEvidence(bitmap:Bitmap):List<OcrRegion> {
        val result=ArrayList<OcrRegion>()
        val original=Tasks.await(recognizer.process(InputImage.fromBitmap(bitmap,0)))
        result.addAll(asRegions(toReadings(original,1f,.86f),bitmap,0))
        val factor=(2700f/max(bitmap.width,bitmap.height)).coerceIn(1f,1.8f)
        if(factor>=1.15f) {
            val enhanced=try {contrastResize(bitmap,factor)} catch(_:OutOfMemoryError){null}
            if(enhanced!=null)try {
                val words=Tasks.await(recognizer.process(InputImage.fromBitmap(enhanced,0)))
                result.addAll(asRegions(toReadings(words,factor,.73f),bitmap,1))
            }catch(_:Exception){}finally {enhanced.recycle()}
        }
        try {result.addAll(asRegions(tiledReadings(bitmap),bitmap,2))}
        catch(_:Exception){} catch(_:OutOfMemoryError){}
        return result
    }

    /** Cropped original or contrast image. Returns unmerged physical lines. */
    fun focusedEvidence(bitmap:Bitmap,enhance:Boolean):List<OcrRegion> {
        val work=if(enhance)contrastResize(bitmap,1f) else bitmap
        try {
            val words=Tasks.await(recognizer.process(InputImage.fromBitmap(work,0)))
            return asRegions(toReadings(words,1f,if(enhance).79f else .89f),
                bitmap,if(enhance)4 else 3)
        } finally {if(work!==bitmap)work.recycle()}
    }

    private fun compact(s:String)''')
])
# Restore coverage of pale/colored balloons. Mask remains closed and eroded.
edit(app/"BalloonMaskDetector.kt",[
("brightness>=182 && chroma<=52","brightness>=166 && chroma<=85"),
("density>=.24f && bw.toFloat()/bh in .35f..9.0f","density>=.18f && bw.toFloat()/bh in .35f..9.0f"),
("if(best.value<max(12,samples/5))return null","if(best.value<max(7,samples/11))return null"),
("if(area.width()<r.width()*1.04f || area.height()<r.height()*1.04f)return null","if(area.width()<r.width()*.92f || area.height()<r.height()*.92f)return null"),
("        return bubble\n    }\n\n    /** Tiny","""        var owned=0;var count=0
        for(iy in 0..8)for(ix in 0..8) {
            val x=r.left+(r.width()-1)*ix/8
            val y=r.top+(r.height()-1)*iy/8
            if(contains(bubble,x,y))owned++
            count++
        }
        if(owned<count*.58f || !contains(bubble,r.centerX(),r.centerY()))return null
        return bubble
    }

    /** Tiny"""),
("max(8,(25*scale).toInt()),max(7,(20*scale).toInt())","max(5,(14*scale).toInt()),max(5,(14*scale).toInt())"),
("if(right-left<20 || bottom-top<16)return null","if(right-left<12 || bottom-top<12)return null"),
])
# A recognizer may produce one partial line and a fuller version. Group by
# physical line, select best corroborated full reading, never concatenate variants.
(app/"LineEvidence.kt").write_text("""package dev.comictranslate.cr
internal object LineEvidence {
    data class Candidate(val text:String,val pass:Int,val confidence:Float)
    private fun key(s:String)=s.lowercase().filter {it.isLetterOrDigit()}
    fun select(values:List<Candidate>):Int {
        require(values.isNotEmpty())
        val keys=values.map {key(it.text)}
        fun support(i:Int)=values.indices.filter {keys[it]==keys[i]}.map {values[it].pass}.distinct().size
        val longest=keys.maxOf {it.length}
        val eligible=values.indices.filter {i ->
            keys[i].isNotBlank() && !(keys[i].length<3 && longest>=4) &&
            !values.indices.any {j -> keys[j].length>keys[i].length &&
                keys[j].contains(keys[i]) && (support(j)>=2 ||
                values[j].confidence>=values[i].confidence-.08f)}
        }
        return (eligible.ifEmpty {values.indices.toList()}).maxWithOrNull(
            compareBy<Int> {support(it)}.thenBy {values[it].confidence}.thenBy {keys[it].length})!!
    }
}
""")
p=app/"ResilientPageTranslator.kt"
edit(p,[
("val original=Tasks.await(ocr.recognize(bitmap))","val original=ocr.pageEvidence(bitmap)"),
("it.bounds.height()>=14 && it.density>=.24f","it.bounds.height()>=14 && it.density>=.18f"),
("val parts=try {Tasks.await(ocr.recognize(large))} finally {if(large!==crop)large.recycle()}","""val parts=try {
                        val evidence=ArrayList<OcrRegion>()
                        try {evidence.addAll(ocr.focusedEvidence(large,false))} catch(_:Exception){}
                        try {evidence.addAll(ocr.focusedEvidence(large,true))} catch(_:Exception){}
                        evidence
                    } finally {if(large!==crop)large.recycle()}"""),
("} finally {crop.recycle()}","} finally {if(crop!==bitmap)crop.recycle()}"),
])
s=p.read_text()
start=s.index("            val filtered=ArrayList<OcrRegion>()")
end=s.index("            if(filtered.isEmpty())continue",start)
s=s[:start]+"""            val clusters=ArrayList<MutableList<OcrRegion>>()
            for(line in items.sortedWith(compareBy<LocatedLine>{it.region.boundingBox.top}
                .thenBy{it.region.boundingBox.left})) {
                val r=line.region
                val cluster=clusters.firstOrNull { group -> group.any { old ->
                    val a=old.boundingBox;val b=r.boundingBox
                    abs(a.centerY()-b.centerY())<=maxOf(2,minOf(a.height(),b.height())/2) &&
                        overlapRatio(a,b)>.55f
                }}
                if(cluster==null)clusters.add(mutableListOf(r)) else cluster.add(r)
            }
            val filtered=clusters.map {group ->
                val best=LineEvidence.select(group.map {
                    LineEvidence.Candidate(it.english,it.readingPass,it.confidence)
                })
                group[best]
            }.toMutableList()
"""+s[end:]
s=s.replace("        unmatched+=unresolved","""        // Count locations, not duplicate OCR passes. A recovered crop line
        // supersedes an unmatched reading of the same original location.
        val remaining=ArrayList<Rect>()
        for(r in original) {
            if(!englishText(r.english) || detector.match(r.boundingBox)!=null)continue
            if(dialogue.any {d -> overlapRatio(d.boundingBox,r.boundingBox)>.8f &&
                compactEnglish(d.english).contains(compactEnglish(r.english))})continue
            if(remaining.none {overlapRatio(it,r.boundingBox)>.65f})remaining.add(r.boundingBox)
        }
        unmatched=remaining.size+unresolved""")
p.write_text(s)
# Never assign a whole dialogue bounding rectangle to a balloon. Use the
# individual verified line ownership and erase only mask-contained pixels.
p=app/"BubbleTextRenderer.kt"
edit(p,[
("val bubble=detector.match(item.bounds)\n            if(bubble==null || bubble.id in used) {skipped++;continue}","""val ink=if(item.ocrInkBounds.isEmpty())listOf(item.bounds) else item.ocrInkBounds
            val owners=ink.map {detector.match(it)}
            val bubble=owners.firstOrNull()
            if(bubble==null || bubble.id in used || owners.any {it?.id!=bubble.id}) {skipped++;continue}"""),
("if(area==null || area.width()<25 || area.height()<20)","if(area==null || area.width()<12 || area.height()<12)"),
("            val ink=if(item.ocrInkBounds.isEmpty())listOf(item.bounds) else item.ocrInkBounds\n            val patches","            val patches"),
("minOf(r,g,b)>=182 &&\n                        maxOf(r,g,b)-minOf(r,g,b)<=52","minOf(r,g,b)>=155 &&\n                        maxOf(r,g,b)-minOf(r,g,b)<=85"),
("if(light.size<max(5,pixels.size/12))","if(light.size<max(3,pixels.size/40))"),
("if(minOf(r,g,b)<210 && maxOf(r,g,b)-minOf(r,g,b)<=52)","if(minOf(r,g,b)<225 && maxOf(r,g,b)-minOf(r,g,b)<=85)"),
("if(count==0 || outsideInk>max(2,count/16))","if(count==0 || outsideInk>max(6,count/2))"),
("if(pixels[i]!=source.getPixel(x,y))out.setPixel(x,y,pixels[i])","if(detector.contains(bubble,x,y) && pixels[i]!=source.getPixel(x,y))out.setPixel(x,y,pixels[i])"),
("if(width<20 || height<16)return null","if(width<12 || height<12)return null"),
("while(size>=max(9f,pageSize*.006f))","while(size>=max(7f,pageSize*.0045f))"),
('typeface=Typeface.create("sans-serif",Typeface.BOLD)','typeface=Typeface.create("sans-serif",Typeface.NORMAL)'),
])
# Keep incomplete pages distinct from runtime failures and force new analysis.
for name in ("ComicTranslateService.kt","ComicReaderActivity.kt"):
    p=app/name
    s=p.read_text().replace("v092","v096")
    if name=="ComicTranslateService.kt":
        s=s.replace("partialPages++\n                                        errors++","partialPages++")
        s=s.replace('" · معربة: "+painted+" · أخطاء: "+errors','" · كاملة: "+painted+" · جزئية: "+partialPages+" · أخطاء: "+errors')
        s=s.replace("painted==0 && errors>0","painted==0 && partialPages==0 && errors>0")
        s=s.replace('painted==0 -> "لم يعثر OCR','painted==0 && partialPages==0 -> "لم يعثر OCR')
    p.write_text(s)
test=root/"app/src/test/java/dev/comictranslate/cr/LineEvidenceTest.kt"
test.parent.mkdir(parents=True,exist_ok=True)
test.write_text("""package dev.comictranslate.cr
import org.junit.Assert.*
import org.junit.Test
class LineEvidenceTest {
    @Test fun longerCorroboratedLineWins() {
        assertEquals(1,LineEvidence.select(listOf(
            LineEvidence.Candidate("HELLO",0,.86f),
            LineEvidence.Candidate("HELLO THERE",3,.89f),
            LineEvidence.Candidate("HELLO THERE",4,.79f))))
    }
    @Test fun minorAlternateDoesNotDiscardPrimary() {
        assertEquals(0,LineEvidence.select(listOf(
            LineEvidence.Candidate("PETER",0,.86f),
            LineEvidence.Candidate("PETFR",1,.73f))))
    }
    @Test fun repeatedTileIsNotIndependentSupport() {
        assertEquals(2,LineEvidence.select(listOf(
            LineEvidence.Candidate("PETFR",2,.69f),
            LineEvidence.Candidate("PETFR",2,.69f),
            LineEvidence.Candidate("PETER",3,.89f))))
    }
}
""")
gradle=root/"app/build.gradle.kts"
s=gradle.read_text()
s,n=re.subn(r'(\bversionCode\s*=\s*)\d+',r'\g<1>13',s)
assert n==1
s,n=re.subn(r'\bversionName\s*=\s*"[^"]+"','versionName = "0.9.6"',s)
assert n==1
gradle.write_text(s)
print("CR 0.9.6: raw multiscale OCR, line evidence, broader balloon coverage, safe mask rendering")
